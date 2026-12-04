import base64
import glob
import json
import os
import random
import time
import uuid
from datetime import datetime, timezone, timedelta

import requests
import streamlit as st

st.set_page_config(page_title="Mesa de Dados", page_icon="🎲", layout="wide")

FUSO_BR = timezone(timedelta(hours=-3))
ARQUIVO_ROLLS = "rolls.json"
DURACAO_ANIMACAO_SEG = 4.0
DURACAO_BALAO_SEG = 144  # 2,4 minutos

DADOS_CONFIG = {
    "d2":    {"lados": 2,    "icone": "🪙", "forma": "circle"},
    "d4":    {"lados": 4,    "icone": "▲",  "forma": "triangle"},
    "d6":    {"lados": 6,    "icone": "■",  "forma": "square"},
    "d8":    {"lados": 8,    "icone": "◆",  "forma": "diamond"},
    "d10":   {"lados": 10,   "icone": "⬟",  "forma": "kite"},
    "d12":   {"lados": 12,   "icone": "⬠",  "forma": "pentagon"},
    "d100":  {"lados": 100,  "icone": "⬢",  "forma": "hexagon"},
    "d666":  {"lados": 666,  "icone": "⛧",  "forma": "star"},
    "d1000": {"lados": 1000, "icone": "◎",  "forma": "octagon"},
}


# --- UTILITÁRIOS DE ARQUIVO / BASE64 ---
def img_para_b64(caminho):
    with open(caminho, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def bytes_para_b64(conteudo):
    return base64.b64encode(conteudo).decode("utf-8")


def carregar_ovos_disponiveis():
    arquivos = sorted(glob.glob("assets/ovos/*.*"))
    ovos = {}
    for arq in arquivos:
        ext = os.path.splitext(arq)[1].lower().replace(".", "")
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
        ovos[os.path.basename(arq)] = f"data:image/{mime};base64,{img_para_b64(arq)}"
    return ovos


def aplicar_wallpaper():
    if os.path.exists("assets/wallpaper.gif") or os.path.exists("assets/wallpaper.webp"):
        b64 = img_para_b64("assets/wallpaper.webp")
        b64 = img_para_b64("assets/wallpaper.gif")
        bg_css = f'background: url("data:image/gif;base64,{b64}") no-repeat center center fixed; background-size: cover;'
    else:
        bg_css = """
        background: linear-gradient(-45deg, #0f172a, #1e1b4b, #31102f, #0f172a);
        background-size: 400% 400%;
        animation: gradienteFundo 15s ease infinite;
        """
    st.markdown(
        f"""
        <style>
        @keyframes gradienteFundo {{
            0% {{ background-position: 0% 50%; }}
            50% {{ background-position: 100% 50%; }}
            100% {{ background-position: 0% 50%; }}
        }}
        .stApp {{
            {bg_css}
        }}
        .wooden-board {{
            background: repeating-linear-gradient(
                90deg,
                #5c3a21 0px,
                #6b4423 40px,
                #54331b 80px,
                #633d20 120px
            );
            border: 8px solid #3a2211;
            border-radius: 16px;
            padding: 24px;
            min-height: 430px;
            box-shadow: inset 0 0 40px rgba(0,0,0,0.65), 0 12px 30px rgba(0,0,0,0.5);
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: center;
            gap: 18px;
        }}
        @keyframes rolarDado {{
            0%   {{ transform: translateY(-40px) rotate(0deg) scale(0.6); opacity: 0.3; }}
            50%  {{ transform: translateY(10px) rotate(360deg) scale(1.15); opacity: 1; }}
            75%  {{ transform: translateY(-6px) rotate(540deg) scale(0.95); }}
            100% {{ transform: translateY(0px) rotate(720deg) scale(1); }}
        }}
        .dado-animado {{
            animation: rolarDado 0.9s cubic-bezier(0.22, 1, 0.36, 1) forwards;
            display: inline-flex;
            flex-direction: column;
            align-items: center;
        }}
        .balao-roll {{
            background: rgba(255, 255, 255, 0.94);
            color: #1a1a1a;
            border-radius: 14px;
            padding: 12px 14px;
            margin-bottom: 12px;
            box-shadow: 0 4px 14px rgba(0,0,0,0.35);
            border-left: 5px solid #d97706;
        }}
        .balao-header {{
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 6px;
        }}
        .balao-avatar {{
            width: 34px;
            height: 34px;
            border-radius: 50%;
            object-fit: cover;
            border: 2px solid #d97706;
        }}
        .status-progresso {{
            background: rgba(0, 0, 0, 0.78);
            color: #fbbf24;
            border: 2px solid #f59e0b;
            border-radius: 12px;
            padding: 16px;
            text-align: center;
            font-size: 20px;
            font-weight: bold;
            letter-spacing: 1px;
            margin-bottom: 14px;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


# --- PERSISTÊNCIA NO GITHUB (COM LIMPEZA > 7 DIAS) ---
def usar_github():
    return all(k in st.secrets for k in ("GITHUB_TOKEN", "GITHUB_REPO"))


def carregar_rolls_github():
    if usar_github():
        repo = st.secrets["GITHUB_REPO"]
        token = st.secrets["GITHUB_TOKEN"]
        url = f"https://api.github.com/repos/{repo}/contents/{ARQUIVO_ROLLS}"
        r = requests.get(url, headers={"Authorization": f"token {token}"})
        if r.status_code == 200:
            conteudo = base64.b64decode(r.json()["content"]).decode("utf-8")
            return json.loads(conteudo), r.json()["sha"]
        return [], None
    if os.path.exists(ARQUIVO_ROLLS):
        with open(ARQUIVO_ROLLS, "r", encoding="utf-8") as f:
            return json.load(f), None
    return [], None


def salvar_roll_github(novo_roll):
    rolls, sha = carregar_rolls_github()
    limite = datetime.now(FUSO_BR) - timedelta(days=7)

    # Remove rolls com mais de 1 semana
    rolls_filtrados = [
        r for r in rolls
        if datetime.fromisoformat(r["timestamp_iso"]) >= limite
    ]
    rolls_filtrados.append({
        "usuario": novo_roll["usuario"],
        "tipo": novo_roll["tipo"],
        "quantidade": novo_roll["quantidade"],
        "valores": novo_roll["valores"],
        "soma": novo_roll["soma"],
        "timestamp_iso": novo_roll["timestamp_iso"],
    })

    conteudo_json = json.dumps(rolls_filtrados, indent=2, ensure_ascii=False)
    if usar_github():
        repo = st.secrets["GITHUB_REPO"]
        token = st.secrets["GITHUB_TOKEN"]
        url = f"https://api.github.com/repos/{repo}/contents/{ARQUIVO_ROLLS}"
        payload = {
            "message": f"Roll de {novo_roll['usuario']} ({novo_roll['quantidade']}{novo_roll['tipo']})",
            "content": base64.b64encode(conteudo_json.encode("utf-8")).decode("utf-8"),
        }
        if sha:
            payload["sha"] = sha
        requests.put(url, headers={"Authorization": f"token {token}"}, json=payload)
    else:
        with open(ARQUIVO_ROLLS, "w", encoding="utf-8") as f:
            f.write(conteudo_json)


# --- ESTADO COMPARTILHADO ENTRE TODOS OS USUÁRIOS ---
@st.cache_resource
def estado_mesa():
    return {
        "em_progresso_ate": 0.0,
        "rolando_por": None,
        "ultimo_roll": None,
        "baloes": [],  # lista de rolls recentes (somem após 144s)
    }


def svg_dado(forma, valor, tipo):
    formas_svg = {
        "circle":   '<circle cx="45" cy="45" r="38" fill="#f59e0b" stroke="#78350f" stroke-width="4"/>',
        "triangle": '<polygon points="45,8 84,78 6,78" fill="#ef4444" stroke="#7f1d1d" stroke-width="4"/>',
        "square":   '<rect x="10" y="10" width="70" height="70" rx="10" fill="#f8fafc" stroke="#334155" stroke-width="4"/>',
        "diamond":  '<polygon points="45,5 85,45 45,85 5,45" fill="#3b82f6" stroke="#1e3a8a" stroke-width="4"/>',
        "kite":     '<polygon points="45,5 82,38 45,85 8,38" fill="#10b981" stroke="#064e3b" stroke-width="4"/>',
        "pentagon": '<polygon points="45,6 84,34 69,80 21,80 6,34" fill="#8b5cf6" stroke="#4c1d95" stroke-width="4"/>',
        "hexagon":  '<polygon points="45,5 82,25 82,65 45,85 8,65 8,25" fill="#ec4899" stroke="#831843" stroke-width="4"/>',
        "star":     '<polygon points="45,5 56,32 85,32 62,50 71,80 45,62 19,80 28,50 5,32 34,32" fill="#991b1b" stroke="#fca5a5" stroke-width="3"/>',
        "octagon":  '<polygon points="28,6 62,6 84,28 84,62 62,84 28,84 6,62 6,28" fill="#0ea5e9" stroke="#0c4a6e" stroke-width="4"/>',
    }
    cor_texto = "#111827" if forma == "square" else "#ffffff"
    tamanho_fonte = "20" if len(str(valor)) >= 3 else "26"
    return (
        f'<div class="dado-animado">'
        f'<svg width="90" height="90" viewBox="0 0 90 90">'
        f'{formas_svg.get(forma, formas_svg["square"])}'
        f'<text x="45" y="53" text-anchor="middle" fill="{cor_texto}" font-size="{tamanho_fonte}" font-weight="bold" font-family="sans-serif">{valor}</text>'
        f'</svg>'
        f'<span style="color:#fde68a; font-size:12px; font-weight:bold; text-shadow:0 1px 3px #000;">{tipo}</span>'
        f'</div>'
    )

# --- INICIALIZAÇÃO DA SESSÃO DO USUÁRIO ---
aplicar_wallpaper()
mesa = estado_mesa()

if "user_id" not in st.session_state:
    st.session_state.user_id = str(uuid.uuid4())
if "tela" not in st.session_state:
    st.session_state.tela = "login"
if "nome" not in st.session_state:
    st.session_state.nome = ""
if "avatar" not in st.session_state:
    st.session_state.avatar = None
if "mostrar_seletor_foto" not in st.session_state:
    st.session_state.mostrar_seletor_foto = False
if "dado_selecionado" not in st.session_state:
    st.session_state.dado_selecionado = "d6"
if "qtd_dados" not in st.session_state:
    st.session_state.qtd_dados = 1


# ==================== TELA 1: LOGIN / AVATAR ====================
if st.session_state.tela == "login":
    _, col_centro, _ = st.columns([1, 1.5, 1])
    with col_centro:
        st.markdown("<h2 style='text-align:center; color:white;'>Entrar na Mesa</h2>", unsafe_allow_html=True)

        # Avatar atual ou ponto de interrogação clicável
        if st.session_state.avatar:
            st.markdown(
                f"<div style='text-align:center;'><img src='{st.session_state.avatar}' style='width:120px;height:120px;border-radius:50%;object-fit:cover;border:4px solid #f59e0b;'></div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                "<div style='width:120px;height:120px;border-radius:50%;background:#1f2937;border:4px dashed #9ca3af;margin:0 auto;display:flex;align-items:center;justify-content:center;font-size:56px;color:#f59e0b;'>?</div>",
                unsafe_allow_html=True,
            )

        if st.button("❓ Selecionar / Alterar Foto", use_container_width=True):
            st.session_state.mostrar_seletor_foto = not st.session_state.mostrar_seletor_foto

        if st.session_state.mostrar_seletor_foto:
            aba_ovos, aba_upload = st.tabs(["🥚 Ovos pré-disponíveis", "📁 Enviar do dispositivo"])
            with aba_ovos:
                ovos = carregar_ovos_disponiveis()
                if ovos:
                    cols = st.columns(min(4, len(ovos)))
                    for i, (nome_arq, data_uri) in enumerate(ovos.items()):
                        with cols[i % len(cols)]:
                            st.image(data_uri, width=70)
                            if st.button("Usar", key=f"ovo_{i}"):
                                st.session_state.avatar = data_uri
                                st.session_state.mostrar_seletor_foto = False
                                st.rerun()
                else:
                    # Fallback caso a pasta assets/ovos/ ainda esteja vazia
                    ovos_padrao = {"Ovo Clássico": "🥚", "Ovo Frito": "🍳", "Ovo Dourado": "🟡", "Ovo Dragão": "🐉"}
                    cols = st.columns(4)
                    for i, (rotulo, emoji) in enumerate(ovos_padrao.items()):
                        svg = f"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='100' height='100'><rect width='100' height='100' fill='%231f2937'/><text x='50%' y='62%' font-size='52' text-anchor='middle'>{emoji}</text></svg>"
                        with cols[i]:
                            if st.button(f"{emoji}", key=f"ovo_fb_{i}", help=rotulo, use_container_width=True):
                                st.session_state.avatar = svg
                                st.session_state.mostrar_seletor_foto = False
                                st.rerun()

            with aba_upload:
                arq_up = st.file_uploader("Escolha uma imagem", type=["png", "jpg", "jpeg", "webp"])
                if arq_up is not None:
                    b64 = bytes_para_b64(arq_up.getvalue())
                    st.session_state.avatar = f"data:{arq_up.type};base64,{b64}"
                    st.session_state.mostrar_seletor_foto = False
                    st.rerun()

        nome_input = st.text_input("Seu nome:", value=st.session_state.nome, placeholder="Digite seu nome...")

        if st.button("OK", type="primary", use_container_width=True):
            if not nome_input.strip():
                st.warning("Digite seu nome antes de continuar.")
            elif not st.session_state.avatar:
                st.warning("Selecione uma foto ou um ovo clicando no botão acima.")
            else:
                st.session_state.nome = nome_input.strip()
                st.session_state.tela = "mesa"
                st.rerun()


# ==================== TELA 2: MESA DE DADOS ====================
elif st.session_state.tela == "mesa":

    @st.fragment(run_every=2)
    def render_mesa_tempo_real():
        agora_ts = time.time()

        # Remove balões com mais de 2,4 min (144 segundos)
        mesa["baloes"] = [b for b in mesa["baloes"] if (agora_ts - b["ts"]) <= DURACAO_BALAO_SEG]

        em_progresso = agora_ts < mesa["em_progresso_ate"]
        outro_rolando = em_progresso and (mesa["rolando_por"] != st.session_state.user_id)

        col_mesa, col_baloes = st.columns([3, 1], gap="medium")

        # --- 3/4 ESQUERDA: CONTROLES + TABULEIRO DE MADEIRA ---
        with col_mesa:
            if outro_rolando:
                st.markdown('<div class="status-progresso">🎲 Rolagem em progresso...</div>', unsafe_allow_html=True)
            else:
                # Botões de seleção dos dados
                cols_dados = st.columns(len(DADOS_CONFIG))
                for idx, (tipo, cfg) in enumerate(DADOS_CONFIG.items()):
                    selecionado = st.session_state.dado_selecionado == tipo
                    with cols_dados[idx]:
                        if st.button(
                            f"{cfg['icone']}\n{tipo}",
                            key=f"btn_{tipo}",
                            type="primary" if selecionado else "secondary",
                            use_container_width=True,
                        ):
                            st.session_state.dado_selecionado = tipo
                            st.rerun()

                # Seletor de quantidade (1 a 12) com setas ▲/▼ e botão Rolar
                c_menos, c_num, c_mais, c_rolar = st.columns([1, 1, 1, 3])
                with c_menos:
                    if st.button("▼", use_container_width=True) and st.session_state.qtd_dados > 1:
                        st.session_state.qtd_dados -= 1
                        st.rerun()
                with c_num:
                    st.markdown(
                        f"<div style='text-align:center;font-size:26px;font-weight:bold;color:white;background:rgba(0,0,0,0.5);border-radius:8px;padding:2px;'>{st.session_state.qtd_dados}</div>",
                        unsafe_allow_html=True,
                    )
                with c_mais:
                    if st.button("▲", use_container_width=True) and st.session_state.qtd_dados < 12:
                        st.session_state.qtd_dados += 1
                        st.rerun()
                with c_rolar:
                    if st.button(
                        f"🎲 Rolar {st.session_state.qtd_dados}{st.session_state.dado_selecionado}",
                        type="primary",
                        use_container_width=True,
                    ):
                        tipo = st.session_state.dado_selecionado
                        qtd = st.session_state.qtd_dados
                        lados = DADOS_CONFIG[tipo]["lados"]
                        valores = [random.randint(1, lados) for _ in range(qtd)]
                        novo_roll = {
                            "id": str(uuid.uuid4()),
                            "usuario": st.session_state.nome,
                            "avatar": st.session_state.avatar,
                            "tipo": tipo,
                            "forma": DADOS_CONFIG[tipo]["forma"],
                            "quantidade": qtd,
                            "valores": valores,
                            "soma": sum(valores),
                            "ts": time.time(),
                            "timestamp_iso": datetime.now(FUSO_BR).isoformat(),
                        }
                        mesa["em_progresso_ate"] = time.time() + DURACAO_ANIMACAO_SEG
                        mesa["rolando_por"] = st.session_state.user_id
                        mesa["ultimo_roll"] = novo_roll
                        mesa["baloes"].insert(0, novo_roll)  # Novo entra no topo e empurra os antigos para baixo
                        salvar_roll_github(novo_roll)
                        st.rerun()

            # Tabuleiro de madeira com animação dos dados
            ultimo = mesa["ultimo_roll"]
            if ultimo:
                dados_html = "".join(svg_dado(ultimo["forma"], v, ultimo["tipo"]) for v in ultimo["valores"])
            else:
                dados_html = "<p style='color:#d6b89c;font-size:18px;'>Escolha os dados acima e clique em Rolar!</p>"

            st.markdown(f'<div class="wooden-board">{dados_html}</div>', unsafe_allow_html=True)

        # --- 1/4 DIREITA: BALÕES DE INFORMAÇÃO ---
        with col_baloes:
            if not mesa["baloes"]:
                st.markdown(
                    "<div style='color:#e5e7eb;text-align:center;opacity:0.7;margin-top:40px;'>Nenhuma rolagem recente</div>",
                    unsafe_allow_html=True,
                )
            for b in mesa["baloes"]:
                valores_str = ", ".join(str(v) for v in b["valores"])
                html_balao = (
                    f'<div class="balao-roll">'
                    f'<div class="balao-header">'
                    f'<img src="{b["avatar"]}" class="balao-avatar"/>'
                    f'<strong>{b["usuario"]}</strong>'
                    f'</div>'
                    f'<div style="font-size:13px;">'
                    f'<b>Rolou:</b> {b["quantidade"]}{b["tipo"]}<br>'
                    f'<b>Dados:</b> [{valores_str}]<br>'
                    f'<b>Soma:</b> <span style="font-size:16px;color:#b45309;font-weight:bold;">{b["soma"]}</span>'
                    f'</div>'
                    f'</div>'
                )
                st.markdown(html_balao, unsafe_allow_html=True)

    render_mesa_tempo_real()
