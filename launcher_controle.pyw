"""Launcher de jogos que abre quando um controle é conectado (Windows).

Instalar:  py -m pip install pygame-ce pillow psutil
Executar:  dê dois cliques neste arquivo
"""
import collections
import ctypes
import gc
import json
import math
import os
import shutil
import string
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

# Permite ler o controle mesmo sem a janela estar em foco
os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
# usa só os drivers do Windows: não conversa direto com o controle (modo Switch/PlayStation)
os.environ["SDL_JOYSTICK_HIDAPI"] = "0"
os.environ["SDL_RENDER_SCALE_QUALITY"] = "1"  # suaviza imagens redimensionadas

try:
    import pygame
    from pygame._sdl2 import controller
    from pygame._sdl2.video import Renderer, Texture
    import psutil
    from PIL import Image, ImageDraw, ImageFilter, ImageOps, ImageTk
except ImportError:
    messagebox.showerror("Launcher", "Instale as dependências:\npy -m pip install pygame-ce pillow psutil")
    sys.exit(1)

# Pré-configuração das APIs do Windows para evitar overhead repetido em loops
_USER32 = ctypes.windll.user32
_KERNEL32 = ctypes.windll.kernel32
_WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

_USER32.GetForegroundWindow.restype = ctypes.c_void_p
_USER32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
_USER32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
_USER32.AllowSetForegroundWindow.argtypes = [ctypes.c_ulong]
_USER32.IsWindow.argtypes = [ctypes.c_void_p]
_USER32.IsIconic.argtypes = [ctypes.c_void_p]
_USER32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
_USER32.BringWindowToTop.argtypes = [ctypes.c_void_p]
_USER32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
_USER32.AttachThreadInput.argtypes = [ctypes.c_ulong, ctypes.c_ulong, ctypes.c_bool]
_USER32.EnumWindows.argtypes = [_WNDENUMPROC, ctypes.c_void_p]
_USER32.IsWindowVisible.argtypes = [ctypes.c_void_p]
_USER32.FindWindowW.restype = ctypes.c_void_p

# no .exe os dados ficam ao lado dele; como script, ao lado do arquivo
PASTA = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
ARQUIVO = os.path.join(PASTA, "jogos.json")
CONFIG = os.path.join(PASTA, "config.json")
PASTA_CAPAS = os.path.join(PASTA, "capas")
LOG = os.path.join(PASTA, "launcher.log")
# fundo, cartão, destaque, texto, texto suave
TEMAS = {"claro": ("#f2f4f8", "#dde2ec", "#2f6bff", "#1b1e27", "#6b7183"),
         "escuro": ("#0f1117", "#222633", "#4d82ff", "#f4f5f8", "#9aa0b4")}
# programas e serviços do sistema que o comando de fechar nunca encerra
PROTEGIDOS = {"launchercontrole.exe", "explorer.exe", "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe",
              "python.exe", "pythonw.exe", "py.exe", "pyw.exe", "dwm.exe", "taskmgr.exe",
              "chrome.exe", "msedge.exe", "firefox.exe", "discord.exe", "opera.exe", "brave.exe",
              "applicationframehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
              "shellexperiencehost.exe", "textinputhost.exe", "cmd.exe", "windowsterminal.exe",
              "gamebar.exe", "gamebarftserver.exe", "xboxpcapp.exe",
              "gameinputredistservice.exe", "gameinputsvc.exe", "gameinputrawinputproxy.exe",
              "gamingservices.exe", "gamingservicesnet.exe", "conhost.exe", "dllhost.exe",
              "svchost.exe", "runtimebroker.exe"}

PREFIXOS_ENV_INTERNOS = ("SDL_", "PYGAME_", "PYTHON", "TCL_", "TK_", "_MEIPASS")


def carregar():
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError):
        messagebox.showerror("Launcher", f"Não consegui ler {ARQUIVO}")
        sys.exit(1)


def salvar(jogos):
    # grava em outro arquivo e troca no final: uma queda de energia não apaga a lista
    with open(ARQUIVO + ".tmp", "w", encoding="utf-8") as f:
        json.dump(jogos, f, ensure_ascii=False, indent=2)
    os.replace(ARQUIVO + ".tmp", ARQUIVO)


TAMANHOS = (100, 90, 80, 70, 60)  # % do tamanho do menu
ORDENS = {"recentes": "Recentes", "nome": "Nome (A-Z)", "jogados": "Mais jogados"}


def carregar_config():
    config = {"tema": "claro", "legendas": True, "fps": 60, "escala": 100, "categorias": [], "ordem": "recentes",
              "seletor": "menu"}
    try:
        with open(CONFIG, encoding="utf-8") as f:
            config.update(json.load(f))
    except (OSError, ValueError, TypeError):
        pass
    if config["tema"] not in TEMAS:
        config["tema"] = "claro"
    if config.get("fps") not in (60, 0):
        config["fps"] = 60
    if config.get("escala") not in TAMANHOS:
        config["escala"] = 100
    if not isinstance(config.get("categorias"), list):
        config["categorias"] = []
    if config.get("ordem") not in ORDENS:
        config["ordem"] = "recentes"
    if config.get("seletor") not in ("menu", "windows"):
        config["seletor"] = "menu"
    return config


def registrar(mensagem):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%d/%m %H:%M:%S ") + mensagem + "\n")
    except OSError:
        pass


def pasta_windows():
    return os.path.normcase(os.environ.get("SystemRoot", r"C:\Windows")) + os.sep


def pasta_do_jogo(exe):
    """Pasta do jogo, ou None se for genérica demais para encerrar tudo que está nela."""
    pasta = os.path.dirname(os.path.normcase(exe))
    genericas = {"desktop", "downloads", "documents", "program files", "program files (x86)",
                 "games", "jogos", "bin", "common", "steamapps", ""}
    if os.path.basename(pasta).lower() in genericas:
        return None
    return pasta + os.sep


def janela_da_frente():
    """(pid, título) do programa que está em primeiro plano."""
    janela = _USER32.GetForegroundWindow()
    if not janela:
        return 0, ""
    pid = ctypes.c_ulong()
    _USER32.GetWindowThreadProcessId(janela, ctypes.byref(pid))
    titulo = ctypes.create_unicode_buffer(200)
    _USER32.GetWindowTextW(janela, titulo, 200)
    return pid.value, titulo.value


def descrever(p):
    try:
        return f"{p.name()} ({p.pid})"
    except psutil.Error:
        return f"processo {p.pid}"


def janela_da_frente_e_gamebar():
    try:
        pid = janela_da_frente()[0]
        return bool(pid) and psutil.Process(pid).name().lower().startswith("gamebar")
    except (psutil.Error, ValueError):
        return False


# NUNCA use Select/View ou Start/Menu: em controles como o GameSir, segurar os dois troca o modo
COMBO = {"l1", "l2", "r1", "r2", "l3", "r3"}


def identificador_da_frente():
    return _USER32.GetForegroundWindow()


def permitir_foco_externo(pid=0xFFFFFFFF):
    """Libera a trava de foco do Windows para o jogo conseguir abrir em primeiro plano."""
    try:
        _USER32.AllowSetForegroundWindow(pid)
    except (AttributeError, OSError):
        pass


def restaurar_janela(janela):
    if not janela or not _USER32.IsWindow(janela):
        return
    if _USER32.IsIconic(janela):
        _USER32.ShowWindow(janela, 9)  # SW_RESTORE
    frente = _USER32.GetForegroundWindow()
    tid_atual = _KERNEL32.GetCurrentThreadId()
    tid_frente = _USER32.GetWindowThreadProcessId(frente, None) if frente else 0
    anexado = False
    if tid_frente and tid_frente != tid_atual:
        anexado = bool(_USER32.AttachThreadInput(tid_atual, tid_frente, True))
    try:
        _USER32.BringWindowToTop(janela)
        _USER32.SetForegroundWindow(janela)
    finally:
        if anexado:
            _USER32.AttachThreadInput(tid_atual, tid_frente, False)


def janela_dos_processos(pids):
    """Encontra a janela principal visível pertencente a um conjunto de PIDs."""
    if not pids:
        return None
    encontrada = []

    def callback(hwnd, _):
        if _USER32.IsWindowVisible(hwnd):
            pid = ctypes.c_ulong()
            _USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                encontrada.append(hwnd)
                return False
        return True

    _USER32.EnumWindows(_WNDENUMPROC(callback), 0)
    return encontrada[0] if encontrada else None


def guardar_capa(origem):
    """Copia a imagem para a pasta do launcher e devolve o caminho relativo."""
    os.makedirs(PASTA_CAPAS, exist_ok=True)
    extensao = os.path.splitext(origem)[1].lower()
    nome = f"capa_{time.time_ns()}{extensao}"
    shutil.copyfile(origem, os.path.join(PASTA_CAPAS, nome))
    return os.path.join("capas", nome)


def caminho_da_capa(capa):
    return os.path.join(os.path.dirname(PASTA_CAPAS), capa)


def importar_capas(jogos):
    """Copia as capas escolhidas em versões anteriores, que ainda estão fora da pasta."""
    mudou = False
    for jogo in jogos:
        capa = jogo.get("capa")
        if capa and os.path.isabs(capa) and os.path.isfile(capa):
            try:
                jogo["capa"] = guardar_capa(capa)
                mudou = True
            except OSError:
                pass
    if mudou:
        salvar(jogos)


_MASCARAS = collections.OrderedDict()
_MASCARAS_LOCK = threading.Lock()
_LUTS_FUNDO = {}


def arredondar(imagem, raio):
    """Cantos arredondados e suaves com máscara reutilizada por dimensão."""
    w, h = imagem.size
    chave = (w, h, raio)
    with _MASCARAS_LOCK:
        mascara = _MASCARAS.get(chave)
        if mascara is not None:
            _MASCARAS.move_to_end(chave)
    if mascara is None:
        # 2x supersampling reduz em 4x o consumo de RAM e CPU mantendo bordas suaves
        bruta = Image.new("L", (w * 2, h * 2), 0)
        ImageDraw.Draw(bruta).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), raio * 2, fill=255)
        mascara = bruta.resize((w, h), Image.LANCZOS)
        with _MASCARAS_LOCK:
            _MASCARAS[chave] = mascara
            while len(_MASCARAS) > 64:
                _MASCARAS.popitem(last=False)
    if imagem.mode != "RGBA":
        imagem = imagem.convert("RGBA")
    imagem.putalpha(mascara)
    return imagem


def lut_tema(tema):
    lut = _LUTS_FUNDO.get(tema)
    if lut is None:
        hex_cor = TEMAS[tema][0].lstrip("#")
        r0, g0, b0 = (int(hex_cor[i:i + 2], 16) for i in (0, 2, 4))
        lut = ([int(v * 0.45 + r0 * 0.55 + 0.5) for v in range(256)] +
               [int(v * 0.45 + g0 * 0.55 + 0.5) for v in range(256)] +
               [int(v * 0.45 + b0 * 0.55 + 0.5) for v in range(256)])
        _LUTS_FUNDO[tema] = lut
    return lut


def preparar_capa_pil(caminho, w, h):
    try:
        with Image.open(caminho) as img:
            img.draft("RGB", (w * 2, h * 2))
            rgb = img.convert("RGB")
        # Pré-redução rápida evita picos de RAM/CPU ao redimensionar capas 4K
        if rgb.width > w * 2 or rgb.height > h * 2:
            rgb.thumbnail((w * 2, h * 2), Image.BILINEAR)
        ajustada = ImageOps.fit(rgb, (w, h), method=Image.LANCZOS)
        return arredondar(ajustada, w // 16)
    except Exception:
        return None


def preparar_fundo_pil(caminho, w, h, tema, rgba=False):
    try:
        # Limita a resolução interna do fundo para economizar VRAM/RAM (a GPU escala suavemente)
        escala = min(1.0, 1280 / max(1, w), 720 / max(1, h))
        tw, th = max(1, int(w * escala)), max(1, int(h * escala))
        with Image.open(caminho) as img:
            img.draft("RGB", (tw * 2, th * 2))
            rgb = img.convert("RGB")
        if rgb.width > tw * 2 or rgb.height > th * 2:
            rgb.thumbnail((tw * 2, th * 2), Image.BILINEAR)
        arte = ImageOps.fit(rgb, (tw, th), method=Image.BILINEAR)
        resultado = arte.point(lut_tema(tema))
        return resultado.convert("RGBA") if rgba else resultado
    except Exception:
        return None


def anel(w, h, cor, espessura, raio):
    """Contorno suave com o miolo transparente (não cobre a arte de fundo)."""
    grande = Image.new("L", (w * 2, h * 2), 0)
    e = espessura * 2
    ImageDraw.Draw(grande).rounded_rectangle(
        (0, 0, w * 2 - 1, h * 2 - 1), raio * 2, outline=255, width=e)
    imagem = Image.new("RGBA", (w, h), cor)
    imagem.putalpha(grande.resize((w, h), Image.LANCZOS))
    return imagem


def ha_quanto_tempo(momento):
    dias = (time.localtime().tm_yday - time.localtime(momento).tm_yday
            if time.localtime().tm_year == time.localtime(momento).tm_year
            else int((time.time() - momento) // 86400))
    if dias <= 0:
        return "hoje"
    return "ontem" if dias == 1 else f"há {dias} dias"


def ordenar(jogos, ordem):
    """Favoritos sempre primeiro; o restante segue a ordem escolhida."""
    if ordem == "nome":
        jogos.sort(key=lambda j: j["nome"].casefold())
    elif ordem == "jogados":
        jogos.sort(key=lambda j: (j.get("vezes", 0), j.get("ultimo", 0)), reverse=True)
    else:
        jogos.sort(key=lambda j: j.get("ultimo", 0), reverse=True)
    jogos.sort(key=lambda j: not j.get("favorito"))


LETRAS = ["1234567890", "qwertyuiop", "asdfghjklç", "zxcvbnm-:'"]
TECLAS = [list(linha) for linha in LETRAS] + [["Maiúsc.", "Espaço", "Apagar", "OK"]]
IMAGENS = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
PROGRAMAS = (".exe", ".lnk", ".url")


def listar_pasta(pasta, extensoes):
    """(pastas, arquivos) que podem ser escolhidos; pasta vazia = lista de discos."""
    if not pasta:
        return [f"{c}:\\" for c in string.ascii_uppercase if os.path.exists(f"{c}:\\")], []
    pastas, arquivos = [], []
    with os.scandir(pasta) as itens:
        for item in itens:
            try:
                if item.name.startswith((".", "$")):
                    continue
                if item.is_dir():
                    pastas.append(item.path)
                elif item.name.lower().endswith(extensoes):
                    arquivos.append(item.path)
            except OSError:
                pass
    return sorted(pastas, key=str.lower), sorted(arquivos, key=str.lower)


def _path_sem_launcher(path_atual):
    """Remove pastas do launcher/PyInstaller do PATH para não interferir nas DLLs dos jogos."""
    ignorar = {
        os.path.normcase(os.path.normpath(PASTA)),
        os.path.normcase(os.path.normpath(os.path.join(PASTA, "_internal"))),
    }
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        ignorar.add(os.path.normcase(os.path.normpath(meipass)))
    partes = []
    for p in path_atual.split(os.pathsep):
        limpo = p.strip().strip('"')
        if limpo and os.path.normcase(os.path.normpath(limpo)) not in ignorar:
            partes.append(p)
    return os.pathsep.join(partes)


def iniciar_programa(caminho):
    """Abre via ShellExecute (igual ao Explorador de Arquivos), sem variáveis/DLLs do launcher."""
    pasta = os.path.dirname(caminho) or None
    permitir_foco_externo()
    guardadas = {
        k: os.environ.pop(k) for k in list(os.environ)
        if k.upper().startswith(PREFIXOS_ENV_INTERNOS)
    }
    path_original = os.environ.get("PATH")
    if path_original is not None:
        os.environ["PATH"] = _path_sem_launcher(path_original)
    try:
        os.startfile(caminho, cwd=pasta)
    finally:
        if path_original is not None:
            os.environ["PATH"] = path_original
        os.environ.update(guardadas)


TODOS, FAVORITOS = "Todos", "Favoritos"


class Launcher:
    def __init__(self):
        self.biblioteca = carregar()     # todos os jogos
        importar_capas(self.biblioteca)
        config = carregar_config()
        self.ordem = config["ordem"]
        self.seletor = config["seletor"]
        self.dialogo_aberto = False
        self.ultima_pasta = ""
        self.dono = None            # controle que está usando o menu
        self.ultimo_erro = ("", 0.0)
        self.encerrando = False
        self.ultima_atividade = 0.0
        self.mostrado_em = 0.0
        ordenar(self.biblioteca, self.ordem)
        self.aba = TODOS
        self.jogos = list(self.biblioteca)  # jogos da aba atual
        self.fator_rolagem = 0.0  # 1.0 no início do deslize até 0.0 no destino
        self.rolando = None
        self.deslocamento = 0.0   # animação das instruções (1 = abaixo da tela)
        self.animacao = None
        self.sel = 0
        self.visivel = False
        self.controles = []
        self.estado_controles = None
        self.proxima_checagem_controles = 0.0
        self.proxima_checagem_foco = 0.0
        self.antes = {}
        self.repetir_em = 0
        self.jogo = None          # jogo aberto por este launcher
        self.confirmando = False
        self.menu_fps = False
        self.opcao_fps = 0
        self.cache = collections.OrderedDict()
        self.pixels_no_cache = 0
        self.proxima_checagem_frente = 0.0
        self.ultimo_pid_titulo_frente = (0, "")
        self.relogio_preciso = False
        self.painel = None        # menu de opções, navegador de arquivos ou teclado
        self.sumidos = set()      # jogos cujo arquivo não existe mais
        self.pil_cache = collections.OrderedDict()
        self.pil_fila = collections.deque()
        self.pil_lock = threading.Lock()
        self.pil_evento = threading.Event()
        self._worker_iniciado = False
        self._fundo_rgba_worker = False
        self.alvos = []           # processos que serão encerrados se confirmar
        self.nome_alvo = ""
        self.tema = config["tema"]
        self.fps = config["fps"]
        self.escala = config["escala"]
        self.categorias = [str(c) for c in config["categorias"]]
        for j in self.biblioteca:
            if j.get("categoria") and j["categoria"] not in self.categorias:
                self.categorias.append(j["categoria"])
        self.legendas = False  # sempre começa oculto; X ou H mostra
        self.ultimo_na_frente = (None, "")
        self.teve_foco = False
        self.frente_ao_mostrar = 0
        self.janela_anterior = None  # para onde o botão B devolve
        self.ultima_janela = None
        self.fora_desde = None
        self.pedido_abrir = None  # avisa quando o atalho é usado de novo

        # controle de itens do canvas para evitar redesenhar a tela inteira a cada quadro
        self.id_fundo = None
        self.fundo_atual = None
        self.id_relogio = None
        self.ultimo_minuto = ""
        self.id_legenda = None
        self.itens_cartas = []
        self.posicoes_cartas = {}
        self.deslocamentos_cartas = {}
        self.max_dx = 0.0
        self.passo_cartas = 0
        self.ultimo_fator_desenhado = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Meus Jogos")
        self.root.configure(bg=TEMAS[self.tema][0])
        self.root.protocol("WM_DELETE_WINDOW", self.esconder)

        self.tela = tk.Canvas(self.root, bg=TEMAS[self.tema][0], highlightthickness=0)
        self.tela.pack(fill="both", expand=True)
        self.tela.bind("<Configure>", lambda e: self.desenhar())
        self.tela.bind("<Motion>", self.mouse_moveu)
        self.tela.tag_bind("btn_fps", "<Button-1>", lambda e: self.abrir_menu_fps())
        self.tela.tag_bind("fps_60", "<Button-1>", lambda e: self.definir_fps(60))
        self.tela.tag_bind("fps_ilimitado", "<Button-1>", lambda e: self.definir_fps(0))
        self.posicao_mouse = None
        self.sumir_mouse = None

        self.root.bind("<Left>", lambda e: self.mover(-1))
        self.root.bind("<Right>", lambda e: self.mover(1))
        self.root.bind("<Return>", lambda e: self.confirmar())
        self.root.bind("<Escape>", lambda e: self.voltar())
        self.root.bind("<Up>", lambda e: self.mover_vertical(-1))
        self.root.bind("<Down>", lambda e: self.mover_vertical(1))
        self.root.bind("o", lambda e: self.menu_opcoes())
        self.root.bind("c", lambda e: self.escolher_capa())
        self.root.bind("<F2>", lambda e: self.renomear())
        self.root.bind("f", lambda e: self.escolher_fundo())
        self.root.bind("<F3>", lambda e: self.remover_fundo())
        self.root.bind("t", lambda e: self.trocar_tema())
        self.root.bind("h", lambda e: self.alternar_legendas())
        self.root.bind("m", lambda e: self.abrir_menu_fps())
        self.root.bind("<F4>", lambda e: self.abrir_menu_fps())
        self.root.bind("<Insert>", lambda e: self.adicionar())
        self.root.bind("<Delete>", lambda e: self.remover())
        self.root.bind("<Control-q>", lambda e: self.encerrar())

        pygame.display.init()  # necessário para processar eventos; não cria janela
        controller.init()

    def tem_grab(self):
        try:
            return not self.encerrando and self.root.grab_current() is not None
        except tk.TclError:
            return False

    def encerrar(self):
        """Encerra o launcher de forma limpa sem gerar TclError no loop."""
        if self.encerrando:
            return
        self.encerrando = True
        self.visivel = False
        self.pil_evento.set()
        self.precisao_do_relogio(False)
        for p in self.controles:
            try:
                p.quit()
            except Exception:
                pass
        self.controles = []
        try:
            self.esconder()
        except Exception:
            pass
        try:
            pygame.quit()
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except tk.TclError:
            pass

    # ---------- taxa de quadros ----------
    def precisao_do_relogio(self, ligar):
        """Sem isso o Windows arredonda as esperas para ~15 ms e a animação engasga."""
        if ligar != self.relogio_preciso:
            try:
                winmm = ctypes.windll.winmm
                (winmm.timeBeginPeriod if ligar else winmm.timeEndPeriod)(1)
                self.relogio_preciso = ligar
            except (AttributeError, OSError):
                pass

    def espera_quadro(self, inicio_quadro):
        if self.fps == 60:
            restante = (1 / 60) - (time.monotonic() - inicio_quadro)
            return max(1, int(restante * 1000))
        return 4

    def abrir_menu_fps(self):
        if self.painel or self.confirmando:
            return
        self.menu_fps = not self.menu_fps
        self.opcao_fps = 0 if self.fps == 60 else 1
        self.desenhar()

    def definir_fps(self, valor):
        self.fps = 60 if valor == 60 else 0
        self.menu_fps = False
        self.salvar_config()
        self.desenhar()

    # ---------- cache e pré-carregamento em segundo plano ----------
    def guardar_no_cache(self, chave, valor):
        self.cache[chave] = valor
        if valor:
            self.pixels_no_cache += valor.width() * valor.height()
        while self.pixels_no_cache > 20_000_000 and len(self.cache) > 14:
            _, antiga = self.cache.popitem(last=False)
            if antiga:
                self.pixels_no_cache -= antiga.width() * antiga.height()

    def limpar_cache(self):
        self.cache.clear()
        self.pixels_no_cache = 0
        with self.pil_lock:
            self.pil_cache.clear()
        self.fundo_atual = None

    def _garantir_worker(self):
        if not self._worker_iniciado:
            self._worker_iniciado = True
            threading.Thread(target=self._worker_imagens, daemon=True).start()

    def _enfileirar_pil(self, tarefa, urgente=False):
        self._garantir_worker()
        chave = tarefa[0]
        with self.pil_lock:
            if chave in self.pil_cache:
                return
            if any(t[0] == chave for t in self.pil_fila):
                if urgente:
                    self.pil_fila = collections.deque(
                        [tarefa] + [t for t in self.pil_fila if t[0] != chave])
                return
            if urgente:
                self.pil_fila.appendleft(tarefa)
            else:
                self.pil_fila.append(tarefa)
        self.pil_evento.set()

    def _worker_imagens(self):
        while not self.encerrando:
            self.pil_evento.wait()
            while not self.encerrando:
                with self.pil_lock:
                    if not self.pil_fila:
                        self.pil_evento.clear()
                        break
                    tarefa = self.pil_fila.popleft()
                chave = tarefa[0]
                with self.pil_lock:
                    ja_tem = chave in self.pil_cache
                if ja_tem or chave in self.cache:
                    continue
                if tarefa[1] == "capa":
                    _, _, caminho, w, h = tarefa
                    img = preparar_capa_pil(caminho, w, h)
                else:
                    _, _, caminho, w, h, tema = tarefa
                    img = preparar_fundo_pil(caminho, w, h, tema, rgba=self._fundo_rgba_worker)
                if not self.visivel:
                    continue
                with self.pil_lock:
                    self.pil_cache[chave] = img
                    self.pil_cache.move_to_end(chave)
                    while len(self.pil_cache) > 48:
                        self.pil_cache.popitem(last=False)

    def agendar_precarregamento(self, L, A, w, h, grande, incluir_fundos=True):
        if not self.visivel or not self.jogos:
            return
        self._garantir_worker()
        total = len(self.jogos)
        ordem = [self.sel]
        for dist in range(1, min(total, 6)):
            for idx in ((self.sel + dist) % total, (self.sel - dist) % total):
                if idx not in ordem:
                    ordem.append(idx)

        fila = collections.deque()
        for pos, idx in enumerate(ordem):
            jogo = self.jogos[idx]
            if jogo.get("capa"):
                caminho = caminho_da_capa(jogo["capa"])
                if pos <= 4:
                    chave_g = (caminho, grande[0], grande[1])
                    if chave_g not in self.cache:
                        fila.append((chave_g, "capa", caminho, grande[0], grande[1]))
                chave_n = (caminho, w, h)
                if chave_n not in self.cache:
                    fila.append((chave_n, "capa", caminho, w, h))
            if incluir_fundos and jogo.get("fundo") and pos <= 2:
                caminho_f = caminho_da_capa(jogo["fundo"])
                chave_f = ("fundo", caminho_f, L, A, self.tema)
                if chave_f not in self.cache:
                    fila.append((chave_f, "fundo", caminho_f, L, A, self.tema))

        with self.pil_lock:
            self.pil_fila = fila
        if fila:
            self.pil_evento.set()

    # ---------- fundo ----------
    def fundo(self, caminho, w, h):
        chave = ("fundo", caminho, w, h, self.tema)
        if chave not in self.cache:
            with self.pil_lock:
                tem_pil = chave in self.pil_cache
                pil_img = self.pil_cache.pop(chave, None)
            if not tem_pil:
                pil_img = preparar_fundo_pil(caminho, w, h, self.tema)
            self.guardar_no_cache(chave, ImageTk.PhotoImage(pil_img) if pil_img else None)
        self.cache.move_to_end(chave)
        return self.cache[chave]

    # ---------- tela ----------
    def salvar_config(self):
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump({"tema": self.tema, "legendas": self.legendas, "fps": self.fps,
                           "escala": self.escala,
                           "categorias": self.categorias, "ordem": self.ordem,
                           "seletor": self.seletor}, f, ensure_ascii=False)
        except OSError:
            pass

    def alternar_legendas(self):
        if self.painel or self.menu_fps:
            return
        self.legendas = not self.legendas
        self.salvar_config()
        if self.animacao:
            self.root.after_cancel(self.animacao)
            self.animacao = None
        if self.legendas:
            self.deslocamento = 1.0
            self.desenhar()
            self.animar(time.monotonic())
        else:
            self.deslocamento = 0.0
            self.desenhar()

    def animar(self, inicio):
        inicio_quadro = time.monotonic()
        andamento = min(1.0, (inicio_quadro - inicio) / 0.25)
        self.deslocamento = (1 - andamento) ** 3
        if self.id_legenda:
            L, A = self.tela.winfo_width(), self.tela.winfo_height()
            self.tela.coords(self.id_legenda, L / 2, A * (.955 + .08 * self.deslocamento))
        else:
            self.desenhar()
        self.animacao = (self.root.after(self.espera_quadro(inicio_quadro), self.animar, inicio)
                         if andamento < 1 else None)

    def trocar_tema(self):
        if self.painel or self.menu_fps:
            return
        self.tema = "escuro" if self.tema == "claro" else "claro"
        self.salvar_config()
        self.root.configure(bg=TEMAS[self.tema][0])
        self.tela.configure(bg=TEMAS[self.tema][0])
        self.desenhar()

    def capa(self, caminho, w, h):
        chave = (caminho, w, h)
        if chave not in self.cache:
            with self.pil_lock:
                tem_pil = chave in self.pil_cache
                pil_img = self.pil_cache.pop(chave, None)
            if not tem_pil:
                pil_img = preparar_capa_pil(caminho, w, h)
            self.guardar_no_cache(chave, ImageTk.PhotoImage(pil_img) if pil_img else None)
        self.cache.move_to_end(chave)
        return self.cache[chave]

    def contorno(self, w, h, cor, espessura, raio):
        chave = ("anel", w, h, cor, espessura, raio)
        if chave not in self.cache:
            self.guardar_no_cache(chave, ImageTk.PhotoImage(anel(w, h, cor, espessura, raio)))
        self.cache.move_to_end(chave)
        return self.cache[chave]

    def bloco(self, w, h, cor, raio):
        chave = ("bloco", w, h, cor, raio)
        if chave not in self.cache:
            self.guardar_no_cache(
                chave, ImageTk.PhotoImage(arredondar(Image.new("RGB", (w, h), cor), raio)))
        self.cache.move_to_end(chave)
        return self.cache[chave]

    def calcular_layout_cartas(self, L, A, sel):
        h = int(A * .42)
        w = int(h * 2 / 3)
        passo = w + int(A * .035)
        grande = (int(w * 1.18), int(h * 1.18))
        diferenca_folga = (grande[0] - w) // 2
        ancora = L * .06 + grande[0] / 2
        if sel > 0:
            ancora += passo
        posicoes = {}
        for i in range(len(self.jogos)):
            desvio = i - sel
            folga = diferenca_folga * ((desvio > 0) - (desvio < 0))
            posicoes[i] = ancora + desvio * passo + folga
        return w, h, passo, grande, posicoes

    def atualizar_cartas(self):
        fator = round(self.fator_rolagem, 4)
        if fator == self.ultimo_fator_desenhado:
            return
        self.ultimo_fator_desenhado = fator
        for idx, item_id, x_novo, dx, y in self.itens_cartas:
            x = x_novo + dx * fator
            self.tela.coords(item_id, x, y)
            self.posicoes_cartas[idx] = x

    def desenhar(self):
        t = self.tela
        L, A = t.winfo_width(), t.winfo_height()
        if A < 100 or not self.visivel:
            return
        _, CARTAO, DESTAQUE, TEXTO, SUAVE = TEMAS[self.tema]

        arte = self.jogos[self.sel].get("fundo") if self.jogos else None
        imagem = self.fundo(caminho_da_capa(arte), L, A) if arte else None
        if (imagem, L, A) != self.fundo_atual:
            if imagem:
                if self.id_fundo:
                    t.itemconfigure(self.id_fundo, image=imagem, state="normal")
                else:
                    self.id_fundo = t.create_image(0, 0, image=imagem, anchor="nw")
                    t.tag_lower(self.id_fundo)
            elif self.id_fundo:
                t.itemconfigure(self.id_fundo, state="hidden")
            self.fundo_atual = (imagem, L, A)
        if imagem:
            SUAVE = TEXTO

        t.delete("conteudo")
        self.itens_cartas = []
        self.posicoes_cartas = {}
        self.id_legenda = None
        self.ultimo_fator_desenhado = None

        def texto(x, y, conteudo, px, cor=TEXTO, negrito=False, tags=("conteudo",), **kw):
            fonte = ("Segoe UI", -max(10, int(A * px)), "bold" if negrito else "normal")
            return t.create_text(x, y, text=conteudo, font=fonte, fill=cor, justify="center",
                                 tags=tags, **kw)

        texto(L * .06, A * .09, "Meus Jogos", .05, negrito=True, anchor="w")
        self.ultimo_minuto = time.strftime("%H:%M")
        self.id_relogio = texto(L * .94, A * .09, self.ultimo_minuto, .035, SUAVE, anchor="e")

        if self.confirmando:
            texto(L / 2, A * .42, f"Deseja encerrar {self.nome_alvo}?", .05, negrito=True, width=L * .8)
            texto(L / 2, A * .55, "O progresso não salvo pode ser perdido.", .028, SUAVE)
            texto(L / 2, A * .68, "A  sim, encerrar        B  não, voltar", .032, DESTAQUE)
            return

        if self.painel:
            self.desenhar_painel(texto, L, A, TEMAS[self.tema])
            return

        if self.menu_fps:
            texto(L / 2, A * .36, "Taxa de quadros", .05, negrito=True)
            texto(L / 2, A * .44, "Escolha o limite de atualização das animações", .024, SUAVE)
            opcoes = [("60 Hz", 0, "fps_60"), ("Ilimitado", 1, "fps_ilimitado")]
            for rotulo, idx, tag_op in opcoes:
                ativo = self.opcao_fps == idx
                cx = L * (.41 if idx == 0 else .59)
                cy = A * .56
                bw, bh = int(L * .14), int(A * .085)
                cor_fundo = DESTAQUE if ativo else CARTAO
                cor_texto = "#ffffff" if ativo else TEXTO
                t.create_image(cx, cy, image=self.bloco(bw, bh, cor_fundo, bh // 4),
                               tags=("conteudo", tag_op))
                texto(cx, cy, rotulo, .028, cor_texto, negrito=ativo,
                      tags=("conteudo", tag_op))
            texto(L / 2, A * .69, "◄ ► escolher   ·   A / Enter confirmar   ·   B / Esc voltar",
                  .024, DESTAQUE)
            return

        if not self.jogos:
            texto(L / 2, A / 2, "Nenhum jogo ainda. Aperte Start ou Insert para adicionar.", .03)
            return

        w, h, passo, grande, posicoes_alvo = self.calcular_layout_cartas(L, A, self.sel)
        self.passo_cartas = passo
        for i, jogo in enumerate(self.jogos):
            escolhido = i == self.sel
            cw, ch = grande if escolhido else (w, h)
            x_novo = posicoes_alvo[i]
            dx = self.deslocamentos_cartas.get(i, 0.0) if self.fator_rolagem else 0.0
            x = x_novo + dx * self.fator_rolagem
            y = A * .47
            if (max(x, x_novo) + cw / 2 < -passo
                    or min(x, x_novo) - cw / 2 > L + passo):
                continue
            self.posicoes_cartas[i] = x
            raio = cw // 16
            sumido = jogo["caminho"] in self.sumidos
            if escolhido:
                b = max(3, int(A * .005))
                vao = max(3, int(A * .006))
                id1 = t.create_image(x, y, image=self.contorno(
                    cw + 2 * (b + vao), ch + 2 * (b + vao), DESTAQUE, b, raio + b + vao),
                    tags=("conteudo",))
                self.itens_cartas.append((i, id1, x_novo, dx, y))
            imagem_capa = (self.capa(caminho_da_capa(jogo["capa"]), cw, ch)
                           if jogo.get("capa") else None)
            if imagem_capa:
                id_capa = t.create_image(x, y, image=imagem_capa, tags=("conteudo",))
                self.itens_cartas.append((i, id_capa, x_novo, dx, y))
            else:
                id_bloco = t.create_image(x, y, image=self.bloco(cw, ch, CARTAO, raio),
                                          tags=("conteudo",))
                id_txt = texto(x, y, jogo["nome"], .028, negrito=True, width=cw * .85)
                self.itens_cartas.extend([(i, id_bloco, x_novo, dx, y), (i, id_txt, x_novo, dx, y)])
            if sumido:
                px, py, d = cw // 2 - int(A * .028), ch // 2 - int(A * .028), int(A * .036)
                selo = t.create_image(x + px, y - py, tags=("conteudo",),
                                      image=self.bloco(d, d, "#e0453a", d // 2))
                sinal = texto(x + px, y - py, "!", .024, "#ffffff", negrito=True)
                self.itens_cartas.extend([(i, selo, x_novo + px, dx, y - py),
                                          (i, sinal, x_novo + px, dx, y - py)])

        ultimo = self.jogos[self.sel].get("ultimo")
        if self.jogos[self.sel]["caminho"] in self.sumidos:
            texto(L / 2, A * .79, "ARQUIVO NÃO ENCONTRADO  ·  A para localizar", .018,
                  "#e0453a", negrito=True)
        elif ultimo:
            recente = ultimo == max(j.get("ultimo", 0) for j in self.jogos)
            rotulo = "JOGADO RECENTEMENTE" if recente else "JOGADO"
            texto(L / 2, A * .79, f"{rotulo}  ·  {ha_quanto_tempo(ultimo)}", .018,
                  DESTAQUE, negrito=True)

        total = len(self.jogos)
        largura, meio = L * .12, A * .905
        espessura = max(2, int(A * .004))
        inicio = L / 2 - largura / 2
        parte = max(largura / total, espessura * 3)
        marca = inicio + (largura - parte) * (self.sel / max(1, total - 1))
        for x0, comprimento, cor in ((inicio, largura, CARTAO), (marca, parte, DESTAQUE)):
            t.create_image(int(x0), int(meio), anchor="w", tags=("conteudo",), image=self.bloco(
                max(1, int(comprimento)), espessura, cor, espessura // 2))
        texto(L * .94, A * .145, f"{self.sel + 1} de {total}", .018, SUAVE, anchor="e")
        texto(L / 2, A * .85, self.jogos[self.sel]["nome"], .04, negrito=True)
        if self.legendas:
            rotulo_fps = "60 Hz" if self.fps == 60 else "Ilimitado"
            texto(L * .94, A * .178, f"FPS: {rotulo_fps}", .015, SUAVE, anchor="e",
                  tags=("conteudo", "btn_fps"))
            self.id_legenda = texto(
                L / 2, A * (.955 + .08 * self.deslocamento),
                "A jogar  ·  B voltar  ·  X ocultar  ·  Y tema  ·  Start/O opções\n"
                "Ins adicionar · F2 nome · C capa · F fundo · F3 sem fundo · "
                "Del remover · Ctrl+Q sair", .015, SUAVE)

        self.agendar_precarregamento(L, A, w, h, grande)

    def ocultar_mouse(self):
        if self.sumir_mouse:
            self.root.after_cancel(self.sumir_mouse)
            self.sumir_mouse = None
        self.tela.configure(cursor="none")
        self.posicao_mouse = self.root.winfo_pointerxy()

    def mouse_moveu(self, evento):
        posicao = (evento.x_root, evento.y_root)
        if posicao == self.posicao_mouse:
            return
        self.posicao_mouse = posicao
        self.ultima_atividade = time.monotonic()
        if self.sumir_mouse:
            self.root.after_cancel(self.sumir_mouse)
        self.tela.configure(cursor="")
        self.sumir_mouse = self.root.after(3000, self.ocultar_mouse)

    def guardar_janela(self):
        """Lembra o que estava na tela antes de o menu aparecer."""
        pid = janela_da_frente()[0]
        if pid == os.getpid():
            return
        if janela_da_frente_e_gamebar():
            self.janela_anterior = self.ultima_janela
        else:
            self.janela_anterior = identificador_da_frente()

    def mostrar(self):
        self.guardar_janela()
        self.frente_ao_mostrar = janela_da_frente()[0]
        self.teve_foco = False
        self.fora_desde = None
        self.visivel = True
        agora = time.monotonic()
        self.ultima_atividade = agora
        self.mostrado_em = agora
        self.verificar_arquivos()
        self.precisao_do_relogio(True)
        self.ocultar_mouse()
        self.root.deiconify()
        self.root.attributes("-fullscreen", True)
        self.root.attributes("-topmost", True)
        self.root.lift()
        self.root.focus_force()
        self.trazer_para_frente()
        self.root.after(500, lambda: self.root.attributes("-topmost", False) if not self.encerrando else None)
        self.desenhar()

    def trazer_para_frente(self):
        self.root.update_idletasks()
        restaurar_janela(int(self.root.wm_frame(), 16))

    def checar_foco(self, agora):
        """Esconde o menu quando outro programa passa para a frente."""
        if agora - self.mostrado_em < 0.6:
            return
        if agora < self.proxima_checagem_foco:
            return
        self.proxima_checagem_foco = agora + 0.1
        pid = janela_da_frente()[0]
        if pid == os.getpid():
            self.teve_foco = True
            self.fora_desde = None
        elif pid and (self.teve_foco or pid != self.frente_ao_mostrar):
            self.fora_desde = self.fora_desde or agora
            if agora - self.fora_desde >= 0.7:
                self.esconder()
        else:
            self.fora_desde = None

    def esconder(self):
        self.visivel = False
        self.precisao_do_relogio(False)
        self.confirmando = False
        self.menu_fps = False
        if self.rolando:
            self.root.after_cancel(self.rolando)
            self.rolando = None
        self.fator_rolagem = 0.0
        self.deslocamentos_cartas.clear()
        if self.animacao:
            self.root.after_cancel(self.animacao)
            self.animacao = None
            self.deslocamento = 0.0
        if not self.encerrando:
            try:
                self.root.withdraw()
            except tk.TclError:
                pass
        self.liberar_memoria()

    def liberar_memoria(self):
        """Menu fechado não precisa de imagens: são recarregadas ao abrir."""
        with self.pil_lock:
            self.pil_fila.clear()
        if not self.encerrando:
            try:
                self.tela.delete("all")
            except tk.TclError:
                pass
        self.id_fundo = self.id_relogio = self.id_legenda = None
        self.itens_cartas = []
        self.posicoes_cartas = {}
        self.painel = None
        self.limpar_cache()
        with _MASCARAS_LOCK:
            _MASCARAS.clear()
        _LUTS_FUNDO.clear()
        gc.collect()

    # ---------- ações ----------
    def mover(self, passo):
        self.ultima_atividade = time.monotonic()
        if self.painel:
            self.mover_painel(passo, 0)
            return
        if self.menu_fps:
            self.opcao_fps = 1 - self.opcao_fps
            self.desenhar()
            return
        if self.jogos and not self.confirmando:
            antes = self.sel
            novo_sel = (self.sel + passo) % len(self.jogos)
            if novo_sel == antes:
                return
            deu_a_volta = novo_sel != antes + passo
            anteriores = dict(self.posicoes_cartas)
            self.sel = novo_sel
            L, A = self.tela.winfo_width(), self.tela.winfo_height()
            self.deslocamentos_cartas = {}
            self.max_dx = 0.0
            if L > 0 and A >= 100 and not deu_a_volta:
                _, _, _, _, de = self.calcular_layout_cartas(L, A, antes)
                _, _, _, _, para = self.calcular_layout_cartas(L, A, self.sel)
                self.deslocamentos_cartas = {
                    i: anteriores.get(i, de[i]) - para[i] for i in para}
                self.max_dx = max(map(abs, self.deslocamentos_cartas.values()), default=0.0)
            self.fator_rolagem = 1.0 if self.max_dx > 0 else 0.0
            if self.rolando:
                self.root.after_cancel(self.rolando)
            self.desenhar()
            agora = time.monotonic()
            if self.fator_rolagem > 0:
                self.rolando = self.root.after(
                    self.espera_quadro(agora), self.deslizar, agora)
            else:
                self.rolando = None

    def deslizar(self, anterior=None):
        agora = time.monotonic()
        dt = min(0.05, max(0.001, agora - anterior)) if anterior is not None else 1 / 60
        if self.fator_rolagem > 0:
            self.fator_rolagem *= 0.65 ** (dt * 60)
            if self.max_dx * self.fator_rolagem < 0.4:
                self.fator_rolagem = 0.0
                self.deslocamentos_cartas.clear()
            self.atualizar_cartas()
        if self.fator_rolagem > 0:
            self.rolando = self.root.after(
                self.espera_quadro(agora), self.deslizar, agora)
        else:
            self.rolando = None

    def confirmar(self):
        self.ultima_atividade = time.monotonic()
        if self.painel:
            if self.painel["tipo"] == "teclado":
                self.teclar()
            else:
                self.painel["itens"][self.painel["sel"]][1]()
            return
        if self.menu_fps:
            self.definir_fps(60 if self.opcao_fps == 0 else 0)
            return
        if self.confirmando:
            self.fechar_jogo()
        else:
            self.abrir()

    def voltar(self):
        self.ultima_atividade = time.monotonic()
        if self.painel:
            self.painel["voltar"]()
            return
        if self.menu_fps:
            self.menu_fps = False
            self.desenhar()
            return
        janela = self.janela_anterior
        if janela:
            restaurar_janela(janela)
        self.esconder()

    def abrir(self):
        if not self.jogos:
            return
        jogo = self.jogos[self.sel]
        if not os.path.isfile(jogo["caminho"]):
            self.sumidos.add(jogo["caminho"])
            self.localizar()
            return
        procs = self.processos_do_jogo()
        if procs:
            if jogo["caminho"] == self.jogo["caminho"]:
                self.esconder()
                hwnd = janela_dos_processos({p.pid for p in procs})
                if hwnd:
                    restaurar_janela(hwnd)
            else:
                self.pedir_fechamento(incluir_janela=False)
            return
        caminho = jogo["caminho"]
        permitir_foco_externo()
        self.esconder()
        try:
            pygame.event.pump()
            self.root.update_idletasks()
        except Exception:
            pass
        time.sleep(0.08)  # aguarda a janela sem bordas fechar antes do jogo iniciar DirectX
        inicio = time.time()
        try:
            iniciar_programa(caminho)
            registrar(f"Abrir {caminho}")
        except OSError as erro:
            registrar(f"Falha ao abrir {caminho}: {erro!r}")
            self.mostrar()
            self.avisar("Não foi possível abrir", str(erro))
            return
        self.jogo = {"nome": jogo["nome"], "caminho": caminho, "inicio": inicio}
        jogo["ultimo"] = inicio
        jogo["vezes"] = jogo.get("vezes", 0) + 1
        ordenar(self.biblioteca, self.ordem)
        self.filtrar(jogo)
        self.fator_rolagem = 0.0
        self.deslocamentos_cartas.clear()
        salvar(self.biblioteca)

    def verificar_arquivos(self):
        self.sumidos = {j["caminho"] for j in self.biblioteca if not os.path.isfile(j["caminho"])}

    # ---------- menu de opções (controle ou teclado) ----------
    def abrir_painel(self, titulo, itens, voltar=None, aviso=""):
        self.painel = {"tipo": "lista", "titulo": titulo, "itens": itens, "sel": 0,
                       "voltar": voltar or self.fechar_painel, "aviso": aviso}
        self.desenhar()

    def fechar_painel(self):
        self.painel = None
        self.desenhar()

    def menu_opcoes(self):
        if self.confirmando or self.menu_fps:
            return
        if self.painel:
            self.fechar_painel()
            return
        itens = []
        if self.jogos:
            itens = [("Renomear", self.teclado), ("Trocar capa", lambda: self.trocar_imagem("capa")),
                     ("Trocar fundo", lambda: self.trocar_imagem("fundo"))]
            if self.jogos[self.sel].get("fundo"):
                itens.append(("Tirar fundo", self.tirar_fundo))
            itens += [("Localizar arquivo do jogo", self.localizar),
                      ("Remover da lista", self.perguntar_remocao)]
        itens.append(("Adicionar jogo", self.adicionar_pelo_menu))
        itens.append(("Taxa de quadros", lambda: (self.fechar_painel(), self.abrir_menu_fps())))
        itens.append(("Fechar", self.fechar_painel))
        self.abrir_painel(self.jogos[self.sel]["nome"] if self.jogos else "Opções", itens)

    def escolher_arquivo(self, titulo, extensoes, escolhido, pasta, multiplo=False):
        if self.seletor == "windows":
            self.dialogo_windows(titulo, extensoes, escolhido, pasta, multiplo)
        else:
            self.navegar(titulo, extensoes, escolhido, pasta, multiplo)

    def dialogo_windows(self, titulo, extensoes, escolhido, pasta, multiplo=False):
        self.dialogo_aberto = True
        self.esconder()
        escolhidos = ()
        try:
            self.root.attributes("-topmost", True)
            self.root.update()
            opcoes = {"parent": self.root, "title": titulo,
                      "filetypes": [("Arquivos", " ".join("*" + e for e in extensoes)),
                                    ("Todos os arquivos", "*.*")]}
            if pasta and os.path.isdir(pasta):
                opcoes["initialdir"] = pasta
            if multiplo:
                escolhidos = filedialog.askopenfilenames(**opcoes)
            else:
                unico = filedialog.askopenfilename(**opcoes)
                escolhidos = (unico,) if unico else ()
        except Exception as erro:
            registrar(f"Erro na janela de arquivos: {erro!r}")
        finally:
            self.root.attributes("-topmost", False)
            self.dialogo_aberto = False
        self.mostrar()
        for caminho in escolhidos:
            escolhido(os.path.normpath(caminho))

    def navegar(self, titulo, extensoes, escolhido, pasta, multiplo=False):
        if pasta and not os.path.isdir(pasta):
            pasta = os.path.expanduser("~")
        try:
            pastas, arquivos = listar_pasta(pasta, extensoes)
            aviso = pasta or "Este computador"
            if pasta:
                self.ultima_pasta = pasta
        except OSError:
            pastas, arquivos, aviso = [], [], "Sem acesso a esta pasta"
        ir = lambda p: (lambda: self.navegar(titulo, extensoes, escolhido, p, multiplo))
        acima = os.path.dirname(pasta) if pasta else ""
        if pasta and acima == pasta:
            acima = ""
        itens = [("Usar a janela de arquivos do Windows", lambda: self.dialogo_windows(
            titulo, extensoes, escolhido, pasta, multiplo))]
        if pasta:
            itens.append(("Voltar uma pasta", ir(acima)))
        itens += [(f"[Pasta]  {os.path.basename(p) or p}", ir(p)) for p in pastas]
        itens += [(os.path.basename(a), lambda a=a: escolhido(a)) for a in arquivos]
        self.abrir_painel(titulo, itens, aviso=aviso)
        self.painel["sel"] = min(1, len(itens) - 1)

    def escolher_seletor(self):
        def aplicar(valor):
            self.seletor = valor
            self.salvar_config()
            self.fechar_painel()

        nomes = {"menu": "Menu do launcher (controle)", "windows": "Janela do Windows (mouse e teclado)"}
        itens = [(r + ("  (atual)" if k == self.seletor else ""), lambda k=k: aplicar(k))
                 for k, r in nomes.items()]
        self.abrir_painel("Seletor de arquivos", itens,
                          aviso="Vale para adicionar jogos, localizar e trocar capas")

    def trocar_imagem(self, campo):
        jogo = self.jogos[self.sel]
        inicial = os.path.join(os.path.expanduser("~"), "Downloads")

        def aplicar(caminho):
            try:
                jogo[campo] = guardar_capa(caminho)
                salvar(self.biblioteca)
            except OSError as erro:
                self.abrir_painel("Não consegui salvar", [("OK", self.fechar_painel)],
                                  aviso=str(erro))
                return
            self.painel = None
            self.limpar_cache()
            self.desenhar()

        self.escolher_arquivo("Escolha a capa" if campo == "capa" else "Escolha o fundo",
                              IMAGENS, aplicar, inicial)

    def tirar_fundo(self):
        self.painel = None
        self.remover_fundo()
        self.desenhar()

    def localizar(self):
        jogo = self.jogos[self.sel]

        def aplicar(caminho):
            jogo["caminho"] = os.path.normpath(caminho)
            salvar(self.biblioteca)
            self.verificar_arquivos()
            self.fechar_painel()

        pasta = os.path.dirname(jogo["caminho"])
        while pasta and not os.path.isdir(pasta) and os.path.dirname(pasta) != pasta:
            pasta = os.path.dirname(pasta)
        self.escolher_arquivo(f"Onde está {jogo['nome']}?", PROGRAMAS, aplicar,
                              pasta if os.path.isdir(pasta) else "")

    def adicionar_pelo_menu(self):
        def aplicar(caminho):
            caminho = os.path.normpath(caminho)
            if any(os.path.normcase(j["caminho"]) == os.path.normcase(caminho)
                   for j in self.biblioteca):
                self.avisar("Já está na biblioteca", os.path.basename(caminho))
                return
            nome = os.path.splitext(os.path.basename(caminho))[0]
            novo = {"nome": nome, "caminho": caminho}
            if self.aba == FAVORITOS:
                novo["favorito"] = True
            elif self.aba != TODOS:
                novo["categoria"] = self.aba
            self.biblioteca.append(novo)
            ordenar(self.biblioteca, self.ordem)
            salvar(self.biblioteca)
            self.filtrar(novo)
            self.verificar_arquivos()
            self.fechar_painel()

        self.escolher_arquivo("Escolha o jogo", PROGRAMAS, aplicar,
                              self.ultima_pasta, multiplo=True)

    def perguntar_remocao(self):
        def remover():
            alvo = self.jogos[self.sel]
            self.biblioteca[:] = [j for j in self.biblioteca if j is not alvo]
            salvar(self.biblioteca)
            self.filtrar()
            self.fechar_painel()

        self.abrir_painel(f"Remover {self.jogos[self.sel]['nome']}?",
                          [("Não", self.fechar_painel), ("Sim, remover", remover)])

    def teclado(self):
        jogo = self.jogos[self.sel]

        def aplicar(nome):
            jogo["nome"] = nome
            ordenar(self.biblioteca, self.ordem)
            salvar(self.biblioteca)
            self.filtrar(jogo)
            self.fechar_painel()

        self.pedir_texto("Renomear", jogo["nome"], aplicar)

    def pedir_texto(self, titulo, texto, ao_confirmar):
        self.painel = {"tipo": "teclado", "titulo": titulo, "texto": texto,
                       "linha": 1, "coluna": 0, "maiusculas": not texto,
                       "ok": ao_confirmar, "voltar": self.fechar_painel}
        self.desenhar()

    def teclar(self):
        p = self.painel
        tecla = TECLAS[p["linha"]][p["coluna"]]
        if tecla == "OK":
            if p["texto"].strip():
                p["ok"](p["texto"].strip())
            return
        if tecla == "Maiúsc.":
            p["maiusculas"] = not p["maiusculas"]
        elif tecla == "Apagar":
            p["texto"] = p["texto"][:-1]
        elif len(p["texto"]) < 60:
            letra = " " if tecla == "Espaço" else tecla
            p["texto"] += letra.upper() if p["maiusculas"] else letra
        self.desenhar()

    def mover_painel(self, dx, dy):
        p = self.painel
        if p["tipo"] == "lista":
            p["sel"] = (p["sel"] + (dy or dx * 8)) % len(p["itens"])
        else:
            p["linha"] = (p["linha"] + dy) % len(TECLAS)
            colunas = len(TECLAS[p["linha"]])
            p["coluna"] = (min(p["coluna"], colunas - 1) + dx) % colunas
        self.desenhar()

    def mover_vertical(self, passo):
        self.ultima_atividade = time.monotonic()
        if self.painel:
            self.mover_painel(0, passo)

    def desenhar_painel(self, texto, L, A, cores):
        t, p = self.tela, self.painel
        _, cartao, destaque, cor_texto, suave = cores

        def botao(x, y, w, h, rotulo, ativo, px=.026):
            t.create_image(x, y, tags=("conteudo",),
                           image=self.bloco(w, h, destaque if ativo else cartao, h // 4))
            texto(x, y, rotulo, px, "#ffffff" if ativo else cor_texto, negrito=ativo)

        if p["tipo"] == "teclado":
            texto(L / 2, A * .22, p["titulo"], .045, negrito=True)
            texto(L / 2, A * .33, p["texto"] + "|", .035, destaque)
            lado = int(A * .075)
            for n, linha in enumerate(TECLAS):
                largura = int(lado * (2.4 if n == len(LETRAS) else 1))
                inicio = L / 2 - (len(linha) - 1) * (largura + 8) / 2
                for c, tecla in enumerate(linha):
                    rotulo = tecla.upper() if p["maiusculas"] and len(tecla) == 1 else tecla
                    botao(inicio + c * (largura + 8), A * .45 + n * (lado + 8), largura, lado,
                          rotulo, (n, c) == (p["linha"], p["coluna"]))
            texto(L / 2, A * .93, "A digitar  ·  X apagar  ·  B cancelar", .018, suave)
            return
        texto(L / 2, A * .17, p["titulo"][:60], .04, negrito=True)
        if p["aviso"]:
            texto(L / 2, A * .235, p["aviso"][-90:], .017, suave)
        primeiro = max(0, min(p["sel"] - 4, len(p["itens"]) - 9))
        for n, (rotulo, _) in enumerate(p["itens"][primeiro:primeiro + 9]):
            if len(rotulo) > 52:
                rotulo = rotulo[:50] + "…"
            botao(L / 2, A * (.30 + n * .068), int(L * .46), int(A * .058), rotulo,
                  primeiro + n == p["sel"], .023)
        texto(L / 2, A * .94, "A escolher  ·  B cancelar", .018, suave)

    # ---------- fechar o jogo ----------
    def processos_do_jogo(self):
        """Processos abertos depois que o jogo foi iniciado e que pertencem a ele."""
        if not self.jogo:
            return []
        caminho = os.path.normcase(self.jogo["caminho"])
        pasta = os.path.dirname(caminho) + os.sep
        windows = pasta_windows()
        novos = {}
        for p in psutil.process_iter(["pid", "ppid", "name", "exe", "create_time"]):
            i = p.info
            nome = (i["name"] or "").lower()
            exe = os.path.normcase(i["exe"] or "")
            if (i["pid"] != os.getpid()
                    and (i["create_time"] or 0) >= self.jogo["inicio"] - 2
                    and nome not in PROTEGIDOS
                    and not exe.startswith(windows)):
                novos[i["pid"]] = p
        achados = set()
        if caminho.endswith(".exe"):
            for pid, p in novos.items():
                exe = os.path.normcase(p.info["exe"] or "")
                if exe == caminho or exe.startswith(pasta):
                    achados.add(pid)
        while True:
            filhos = {pid for pid, p in novos.items() if p.info["ppid"] in achados} - achados
            if not filhos:
                break
            achados |= filhos
        return [novos[pid] for pid in achados]

    def processo_da_frente(self):
        """O programa em primeiro plano, mesmo que não tenha sido aberto pelo menu."""
        pid, titulo = janela_da_frente()
        if not pid or pid == os.getpid():
            return None, ""
        try:
            p = psutil.Process(pid)
            nome, exe = p.name(), os.path.normcase(p.exe())
        except (psutil.Error, OSError, ValueError):
            return None, ""
        if nome.lower() in PROTEGIDOS or exe.startswith(pasta_windows()):
            return None, ""
        return p, titulo or nome

    def aberto_pelo_menu(self, p):
        try:
            if not self.jogo or self.jogo["caminho"].lower().endswith(".exe"):
                return False
            criado = p.create_time()
            return self.jogo["inicio"] - 2 <= criado <= self.jogo["inicio"] + 120
        except (psutil.Error, OSError):
            return False

    def jogos_em_execucao(self):
        """Jogos da lista que estão rodando, mesmo que abertos fora do menu."""
        cadastrados = {os.path.normcase(j["caminho"]): j["nome"] for j in self.biblioteca}
        achados = {}
        for p in psutil.process_iter(["exe"]):
            exe = os.path.normcase(p.info["exe"] or "")
            if exe in cadastrados:
                achados[p.pid] = (p, cadastrados[exe])
        return achados

    def completar_alvos(self, alvos):
        """Inclui filhos e outros processos da mesma pasta (inicializadores do jogo)."""
        windows = pasta_windows()
        pastas = set()
        for p in alvos.values():
            try:
                pastas.add(pasta_do_jogo(p.exe()))
            except (psutil.Error, OSError):
                pass
        pastas.discard(None)
        for p in psutil.process_iter(["name", "exe"]):
            nome = (p.info["name"] or "").lower()
            exe = os.path.normcase(p.info["exe"] or "")
            if (p.pid != os.getpid() and nome not in PROTEGIDOS
                    and not exe.startswith(windows)
                    and any(exe.startswith(pasta) for pasta in pastas)):
                alvos[p.pid] = p
        for p in list(alvos.values()):
            try:
                for filho in p.children(recursive=True):
                    fnome = filho.name().lower()
                    fexe = os.path.normcase(filho.exe() or "")
                    if (filho.pid != os.getpid() and fnome not in PROTEGIDOS
                            and not fexe.startswith(windows)):
                        alvos[filho.pid] = filho
            except (psutil.Error, OSError):
                pass
        return alvos

    def pedir_fechamento(self, incluir_janela=True):
        alvos = {p.pid: p for p in self.processos_do_jogo()}
        nome = self.jogo["nome"] if alvos else ""
        for pid, (p, n) in self.jogos_em_execucao().items():
            alvos[pid], nome = p, nome or n
        if incluir_janela and not alvos:
            p, titulo = self.processo_da_frente()
            if not p and janela_da_frente_e_gamebar():
                p, titulo = self.ultimo_na_frente
            if p and self.aberto_pelo_menu(p):
                alvos[p.pid], nome = p, titulo
        alvos = self.completar_alvos(alvos)
        self.alvos, self.nome_alvo = list(alvos.values()), nome
        self.confirmando = bool(alvos)
        self.menu_fps = False
        self.painel = None
        registrar("Menu chamado. Na frente: %s. Encontrados: %s" % (
            janela_da_frente()[1] or "?", [descrever(p) for p in self.alvos] or "nenhum"))
        self.mostrar()

    def fechar_jogo(self):
        negados = []
        mataveis = []
        for p in self.alvos:
            try:
                p.kill()
                mataveis.append(p)
            except psutil.NoSuchProcess:
                pass
            except psutil.AccessDenied:
                negados.append(descrever(p))
        vivos = []
        if mataveis:
            try:
                _, vivos = psutil.wait_procs(mataveis, timeout=3)
            except psutil.Error:
                vivos = [p for p in mataveis if p.is_running()]
        restantes = [descrever(p) for p in vivos]
        registrar("Encerrar %s. Negados: %s. Ainda vivos: %s" % (self.nome_alvo, negados, restantes))
        self.alvos = []
        self.confirmando = False
        self.mostrar()
        if negados or restantes:
            self.avisar("Não consegui encerrar", ", ".join(negados or restantes)
                        + " · tente executar o launcher como administrador")
        else:
            self.jogo = None

    def escolher_capa(self):
        if self.painel or not self.jogos or self.confirmando or self.menu_fps:
            return
        self.root.attributes("-topmost", False)
        caminho = filedialog.askopenfilename(
            parent=self.root, title=f"Capa de {self.jogos[self.sel]['nome']}",
            filetypes=[("Imagens", "*.jpg *.jpeg *.png *.webp *.bmp")])
        if caminho:
            try:
                self.jogos[self.sel]["capa"] = guardar_capa(os.path.normpath(caminho))
                self.limpar_cache()
                salvar(self.biblioteca)
            except OSError as erro:
                messagebox.showerror("Não consegui salvar a capa", str(erro), parent=self.root)
        self.mostrar()

    def escolher_fundo(self):
        if self.painel or not self.jogos or self.confirmando or self.menu_fps:
            return
        self.root.attributes("-topmost", False)
        caminho = filedialog.askopenfilename(
            parent=self.root, title=f"Fundo de {self.jogos[self.sel]['nome']}",
            filetypes=[("Imagens", "*.jpg *.jpeg *.png *.webp *.bmp")])
        if caminho:
            try:
                self.jogos[self.sel]["fundo"] = guardar_capa(os.path.normpath(caminho))
                self.limpar_cache()
                salvar(self.biblioteca)
            except OSError as erro:
                messagebox.showerror("Não consegui salvar o fundo", str(erro), parent=self.root)
        self.mostrar()

    def remover_fundo(self):
        if (self.jogos and not self.confirmando and not self.menu_fps
                and self.jogos[self.sel].pop("fundo", None)):
            salvar(self.biblioteca)
            self.desenhar()

    def renomear(self):
        if self.painel or not self.jogos or self.confirmando or self.menu_fps:
            return
        self.root.attributes("-topmost", False)
        jogo = self.jogos[self.sel]
        nome = simpledialog.askstring("Renomear", "Nome do jogo:",
                                      initialvalue=jogo["nome"], parent=self.root)
        if nome and nome.strip():
            jogo["nome"] = nome.strip()
            salvar(self.biblioteca)
        self.mostrar()

    def adicionar(self):
        if self.painel:
            return
        self.root.attributes("-topmost", False)
        caminhos = filedialog.askopenfilenames(
            parent=self.root, title="Escolha os jogos",
            filetypes=[("Jogos e atalhos", "*.exe *.lnk *.url"), ("Todos", "*.*")])
        ultimo = None
        for c in caminhos:
            c = os.path.normpath(c)
            if any(os.path.normcase(j["caminho"]) == os.path.normcase(c) for j in self.biblioteca):
                continue
            nome = os.path.splitext(os.path.basename(c))[0]
            ultimo = {"nome": nome, "caminho": c}
            self.biblioteca.append(ultimo)
        if ultimo:
            ordenar(self.biblioteca, self.ordem)
            salvar(self.biblioteca)
            self.filtrar(ultimo)
        self.mostrar()

    def remover(self):
        if self.painel or not self.jogos or self.confirmando or self.menu_fps:
            return
        self.root.attributes("-topmost", False)
        alvo = self.jogos[self.sel]
        if messagebox.askyesno("Remover", f"Remover '{alvo['nome']}' da lista?", parent=self.root):
            self.biblioteca[:] = [j for j in self.biblioteca if j is not alvo]
            salvar(self.biblioteca)
            self.filtrar()
        self.mostrar()

    # ---------- controle ----------
    def ler_botoes(self, c, apenas_atalho=False):
        """Botões apertados em UM controle. Em segundo plano lê só Home/COMBO para poupar energia."""
        apertados = set()
        if c.get_button(pygame.CONTROLLER_BUTTON_GUIDE):
            apertados.add("home")
        for nome, botao in (("l1", pygame.CONTROLLER_BUTTON_LEFTSHOULDER),
                            ("r1", pygame.CONTROLLER_BUTTON_RIGHTSHOULDER),
                            ("l3", pygame.CONTROLLER_BUTTON_LEFTSTICK),
                            ("r3", pygame.CONTROLLER_BUTTON_RIGHTSTICK)):
            if c.get_button(botao):
                apertados.add(nome)
        if c.get_axis(pygame.CONTROLLER_AXIS_TRIGGERLEFT) > 16000:
            apertados.add("l2")
        if c.get_axis(pygame.CONTROLLER_AXIS_TRIGGERRIGHT) > 16000:
            apertados.add("r2")
        if apenas_atalho:
            return apertados

        for nome, botao in (("a", pygame.CONTROLLER_BUTTON_A),
                            ("b", pygame.CONTROLLER_BUTTON_B),
                            ("y", pygame.CONTROLLER_BUTTON_Y),
                            ("x", pygame.CONTROLLER_BUTTON_X),
                            ("start", pygame.CONTROLLER_BUTTON_START),
                            ("esq", pygame.CONTROLLER_BUTTON_DPAD_LEFT),
                            ("dir", pygame.CONTROLLER_BUTTON_DPAD_RIGHT),
                            ("cima", pygame.CONTROLLER_BUTTON_DPAD_UP),
                            ("baixo", pygame.CONTROLLER_BUTTON_DPAD_DOWN)):
            if c.get_button(botao):
                apertados.add(nome)
        y = c.get_axis(pygame.CONTROLLER_AXIS_LEFTY)
        if y < -20000:
            apertados.add("cima")
        elif y > 20000:
            apertados.add("baixo")
        x = c.get_axis(pygame.CONTROLLER_AXIS_LEFTX)
        if x < -16000:
            apertados.add("esq")
        elif x > 16000:
            apertados.add("dir")
        return apertados

    def atualizar_controles(self, agora):
        if agora < self.proxima_checagem_controles:
            return
        self.proxima_checagem_controles = agora + 0.25
        total = pygame.joystick.get_count()
        validos = tuple(i for i in range(total) if controller.is_controller(i))
        estado_atual = (total, validos)
        if estado_atual == self.estado_controles:
            return
        tinha = len(self.controles)
        for p in self.controles:
            try:
                p.quit()
            except Exception:
                pass
        self.estado_controles = estado_atual
        self.controles = [controller.Controller(i) for i in validos]
        self.antes = {i: self.ler_botoes(c, apenas_atalho=not self.visivel)
                      for i, c in enumerate(self.controles)}
        self.dono = 0 if self.controles else None
        if tinha == 0 and self.controles:
            self.mostrar()
        elif total == 0:
            self.esconder()

    def comandos(self, botoes, novos, agora):
        self.ultima_atividade = agora
        setas = {"esq", "dir", "cima", "baixo"}
        if botoes & setas and (novos & setas or agora >= self.repetir_em):
            if "esq" in botoes or "dir" in botoes:
                self.mover(-1 if "esq" in botoes else 1)
            else:
                self.mover_vertical(-1 if "cima" in botoes else 1)
            self.repetir_em = agora + (0.4 if novos else 0.15)
        if "a" in novos:
            self.confirmar()
        elif "b" in novos:
            self.voltar()
        elif "start" in novos:
            self.menu_opcoes()
        elif "x" in novos:
            if self.painel and self.painel["tipo"] == "teclado":
                self.painel["texto"] = self.painel["texto"][:-1]
                self.desenhar()
            else:
                self.alternar_legendas()
        elif "y" in novos:
            self.trocar_tema()
        elif "l1" in novos:
            self.trocar_aba(-1)
        elif "r1" in novos:
            self.trocar_aba(1)

    def processar_eventos(self):
        pygame.event.pump()

    def quadro(self):
        pass

    def esta_animando(self):
        return False

    def _intervalo_ciclo(self, inicio_ciclo):
        if not self.visivel:
            return 250 if not self.controles else 50
        if self.esta_animando() or (time.monotonic() - self.ultima_atividade < 0.4):
            return 1
        return 50

    def avisar(self, titulo, mensagem):
        self.abrir_painel(titulo, [("OK", self.fechar_painel)], aviso=mensagem)

    def filtrar(self, manter=None):
        self.jogos = list(self.biblioteca)
        posicao = next((i for i, j in enumerate(self.jogos) if j is manter), None)
        if posicao is None:
            posicao = max(0, min(self.sel, len(self.jogos) - 1))
        self.sel = posicao

    def ciclo(self):
        if self.encerrando:
            return
        inicio_ciclo = time.monotonic()
        try:
            self.processar_eventos()
            if self.encerrando:
                return
            agora = time.monotonic()
            self.atualizar_controles(agora)
            if self.pedido_abrir and _KERNEL32.WaitForSingleObject(
                    self.pedido_abrir, 0) == 0:
                self.mostrar()
            if self.dialogo_aberto:
                return
            apenas_atalho = not self.visivel
            estado = {i: self.ler_botoes(c, apenas_atalho=apenas_atalho)
                      for i, c in enumerate(self.controles)}
            novos_de = {i: b - self.antes.get(i, set()) for i, b in estado.items()}
            self.antes = estado

            if self.visivel:
                self.checar_foco(agora)
                if self.id_relogio:
                    minuto = time.strftime("%H:%M")
                    if minuto != self.ultimo_minuto:
                        self.ultimo_minuto = minuto
                        self.tela.itemconfigure(self.id_relogio, text=minuto)

            if not self.visivel and agora >= self.proxima_checagem_frente:
                self.proxima_checagem_frente = agora + 0.6
                atual_frente = janela_da_frente()
                if atual_frente != self.ultimo_pid_titulo_frente:
                    self.ultimo_pid_titulo_frente = atual_frente
                    frente = self.processo_da_frente()
                    if frente[0]:
                        self.ultimo_na_frente = frente
                        self.ultima_janela = identificador_da_frente()

            abriu = next((i for i, b in estado.items()
                          if "home" in novos_de[i] or (COMBO <= b and novos_de[i] & COMBO)), None)
            if abriu is not None:
                if not self.confirmando and not self.tem_grab():
                    self.dono = abriu
                    self.pedir_fechamento(incluir_janela=not self.visivel)
            elif (self.visivel and not self.tem_grab()
                  and self.fora_desde is None):
                dono = self.dono
                if dono not in estado:
                    dono = self.dono = next((i for i, n in novos_de.items() if n), None)
                if dono is not None:
                    self.comandos(estado[dono], novos_de[dono], agora)
        except pygame.error:
            self.estado_controles = None
            self.proxima_checagem_controles = 0.0
        except Exception as erro:
            if self.encerrando:
                return
            texto = f"{type(erro).__name__}: {erro}"
            if texto != self.ultimo_erro[0] or time.monotonic() - self.ultimo_erro[1] > 5:
                registrar("ERRO\n" + traceback.format_exc())
                self.ultimo_erro = (texto, time.monotonic())
                try:
                    if self.visivel:
                        self.avisar("Algo deu errado", texto)
                except Exception:
                    pass
        finally:
            if not self.encerrando:
                try:
                    self.quadro()
                except Exception as erro:
                    registrar(f"Erro ao desenhar: {erro!r}")
                    self.esconder()
                intervalo = self._intervalo_ciclo(inicio_ciclo)
                try:
                    self.root.after(intervalo, self.ciclo)
                except tk.TclError:
                    pass

    def iniciar(self):
        self.ciclo()
        if not self.jogos:
            self.mostrar()
        self.root.mainloop()


class LauncherGPU(Launcher):
    """Mesma lógica do Launcher; a tela é desenhada pela placa de vídeo (pygame)."""
    TITULO = "Meus Jogos - Launcher"

    def __init__(self):
        super().__init__()
        pygame.font.init()
        self.janela = self.tela_gpu = None
        self.texturas = collections.OrderedDict()
        self.pixels_texturas = 0
        self.fontes = {}
        self.ultimo_minuto_gpu = ""
        self._fundo_rgba_worker = True
        self._sujo = True
        self._aguardando_texturas = False
        self._timer_fundo = None
        self.zerar_animacao()

    def marcar_sujo(self):
        self._sujo = True
        self.ultima_atividade = time.monotonic()

    def zerar_animacao(self):
        self.camera = float(self.sel)
        self.zoom = {}
        self.fundo_atual = self.fundo_anterior = None
        self.mistura = 1.0
        self.subida = 1.0
        self.instante = time.perf_counter()
        self.mouse_ate = 0.0
        self._sujo = True

    def esta_animando(self):
        if abs(self.camera - self.sel) > 0.001:
            return True
        if self.mistura < 1.0:
            return True
        if self.legendas and self.subida > 0.001:
            return True
        if self._aguardando_texturas:
            return True
        return any(0.002 < z < 0.998 for z in self.zoom.values())

    def _intervalo_ciclo(self, inicio_ciclo):
        if not self.visivel:
            return 250 if not self.controles else 50
        if self._sujo or self.esta_animando():
            return self.espera_quadro(inicio_ciclo)
        return 50

    # ---------- janela ----------
    def mostrar(self):
        self.guardar_janela()
        self.frente_ao_mostrar = janela_da_frente()[0]
        self.teve_foco = False
        self.fora_desde = None
        agora = time.monotonic()
        self.ultima_atividade = agora
        self.mostrado_em = agora
        if self.janela is None:
            largura, altura = pygame.display.get_desktop_sizes()[0]
            self.janela = pygame.Window(self.TITULO, (largura, altura),
                                        position=(0, 0), borderless=True)
            try:
                self.tela_gpu = Renderer(self.janela, accelerated=1, vsync=True)
            except Exception:
                self.tela_gpu = Renderer(self.janela)
            self.L, self.A = self.janela.size
            self.zerar_animacao()
        self.visivel = True
        self._sujo = True
        self.precisao_do_relogio(True)
        self.verificar_arquivos()
        pygame.mouse.set_visible(False)
        self.trazer_para_frente()
        # agenda carregamento assíncrono em segundo plano para não travar a abertura
        w, h = self.tamanho_capa()
        e = self.escala / 100
        grande = (int(w * 1.18 * e), int(h * 1.18 * e))
        self.agendar_precarregamento(self.L, self.A, int(w * e), int(h * e), grande)

    def trazer_para_frente(self):
        try:
            self.janela.focus()
            hwnd = _USER32.FindWindowW(None, self.TITULO)
            if hwnd:
                restaurar_janela(hwnd)
        except (AttributeError, OSError, pygame.error):
            pass

    def esconder(self):
        self.visivel = False
        self.precisao_do_relogio(False)
        if self._timer_fundo:
            self.root.after_cancel(self._timer_fundo)
            self._timer_fundo = None
        self.dono = None
        self.confirmando = False
        self.menu_fps = False
        self.painel = None
        self._aguardando_texturas = False
        self.zoom.clear()
        self.fundo_atual = self.fundo_anterior = None
        with self.pil_lock:
            self.pil_fila.clear()
            self.pil_cache.clear()
        self.texturas.clear()
        self.pixels_texturas = 0
        self.tela_gpu = None
        if self.janela is not None:
            self.janela.destroy()
            self.janela = None
        pygame.mouse.set_visible(True)
        with _MASCARAS_LOCK:
            _MASCARAS.clear()
        _LUTS_FUNDO.clear()
        gc.collect()

    def desenhar(self):
        self.marcar_sujo()

    def limpar_cache(self):
        self.texturas.clear()
        self.pixels_texturas = 0
        with self.pil_lock:
            self.pil_cache.clear()
        self.fundo_atual = self.fundo_anterior = None
        self._sujo = True

    def avisar(self, titulo, mensagem):
        self.abrir_painel(titulo, [("OK", self.fechar_painel)], aviso=mensagem)

    # ---------- categorias e favoritos ----------
    def abas(self):
        return [TODOS, FAVORITOS] + self.categorias

    def filtrar(self, manter=None):
        if self.aba == TODOS:
            self.jogos = list(self.biblioteca)
        elif self.aba == FAVORITOS:
            self.jogos = [j for j in self.biblioteca if j.get("favorito")]
        else:
            self.jogos = [j for j in self.biblioteca if j.get("categoria") == self.aba]
        posicao = next((i for i, j in enumerate(self.jogos) if j is manter), None)
        if posicao is None:
            posicao = max(0, min(self.sel, len(self.jogos) - 1))
        self.sel = posicao
        self.camera = float(posicao)
        self.zoom = {}
        self.marcar_sujo()

    def trocar_aba(self, passo):
        if self.painel or self.confirmando:
            return
        abas = self.abas()
        self.aba = abas[(abas.index(self.aba) + passo) % len(abas)]
        self.sel = 0
        self.filtrar()

    def alternar_favorito(self):
        if not self.jogos:
            return
        jogo = self.jogos[self.sel]
        jogo["favorito"] = not jogo.get("favorito")
        ordenar(self.biblioteca, self.ordem)
        salvar(self.biblioteca)
        self.filtrar(jogo)
        self.painel = None
        self.marcar_sujo()

    def mover_para(self):
        jogo = self.jogos[self.sel]

        def aplicar(categoria):
            if categoria:
                jogo["categoria"] = categoria
            else:
                jogo.pop("categoria", None)
            salvar(self.biblioteca)
            self.filtrar(jogo)
            self.fechar_painel()

        marca = lambda c: "  (atual)" if jogo.get("categoria", "") == c else ""
        itens = [(c + marca(c), lambda c=c: aplicar(c)) for c in self.categorias]
        itens.append(("Sem categoria" + marca(""), lambda: aplicar("")))
        itens.append(("+ Nova categoria", lambda: self.nova_categoria(aplicar)))
        self.abrir_painel("Mover para", itens, aviso=jogo["nome"])

    def nome_livre(self, nome):
        return nome.lower() not in [a.lower() for a in self.abas() + ["Favoritos", "Sem categoria"]]

    def nova_categoria(self, depois=None):
        def criar(nome):
            nome = nome[:24]
            if nome in self.categorias:
                pass
            elif self.nome_livre(nome):
                self.categorias.append(nome)
                self.salvar_config()
            else:
                self.avisar("Nome reservado", "Escolha outro nome para a categoria")
                return
            if depois:
                depois(nome)
            else:
                self.aba = nome
                self.sel = 0
                self.filtrar()
                self.fechar_painel()

        self.pedir_texto("Nova categoria", "", criar)

    def gerenciar_categorias(self):
        itens = [(c, lambda c=c: self.menu_categoria(c)) for c in self.categorias]
        itens.append(("Concluir", self.fechar_painel))
        self.abrir_painel("Gerenciar categorias", itens,
                          aviso="Todos e Favoritos ficam sempre no começo")

    def menu_categoria(self, nome, selecionado=0):
        posicao = self.categorias.index(nome)

        def mover(passo):
            novo = posicao + passo
            if 0 <= novo < len(self.categorias):
                self.categorias.insert(novo, self.categorias.pop(posicao))
                self.salvar_config()
            self.menu_categoria(nome, 0 if passo < 0 else 1)

        itens = [("Mover para a esquerda", lambda: mover(-1)),
                 ("Mover para a direita", lambda: mover(1)),
                 ("Renomear", lambda: self.renomear_categoria(nome)),
                 ("Excluir", lambda: self.excluir_categoria(nome)),
                 ("Voltar", self.gerenciar_categorias)]
        ordem = "  |  ".join(f"[{c}]" if c == nome else c for c in self.categorias)
        self.abrir_painel(nome, itens, voltar=self.gerenciar_categorias, aviso=ordem)
        self.painel["sel"] = selecionado

    def renomear_categoria(self, antiga):
        def aplicar(nome):
            nome = nome[:24]
            if nome != antiga:
                if not self.nome_livre(nome) and nome.lower() != antiga.lower():
                    self.avisar("Nome em uso", "Já existe uma categoria com esse nome")
                    return
                self.categorias[self.categorias.index(antiga)] = nome
                for j in self.biblioteca:
                    if j.get("categoria") == antiga:
                        j["categoria"] = nome
                if self.aba == antiga:
                    self.aba = nome
                self.salvar_config()
                salvar(self.biblioteca)
                self.filtrar()
            self.gerenciar_categorias()

        self.pedir_texto("Renomear categoria", antiga, aplicar)

    def excluir_categoria(self, nome):
        def excluir():
            for j in self.biblioteca:
                if j.get("categoria") == nome:
                    del j["categoria"]
            self.categorias.remove(nome)
            if self.aba == nome:
                self.aba = TODOS
                self.sel = 0
            self.salvar_config()
            salvar(self.biblioteca)
            self.filtrar()
            self.gerenciar_categorias()

        self.abrir_painel(f"Excluir a categoria {nome}?",
                          [("Não", lambda: self.menu_categoria(nome)), ("Sim, excluir", excluir)],
                          voltar=lambda: self.menu_categoria(nome),
                          aviso="Os jogos continuam na biblioteca")

    def escolher_ordem(self):
        def aplicar(ordem):
            atual = self.jogos[self.sel] if self.jogos else None
            self.ordem = ordem
            ordenar(self.biblioteca, ordem)
            self.salvar_config()
            salvar(self.biblioteca)
            self.filtrar(atual)
            self.fechar_painel()

        itens = [(r + ("  (atual)" if k == self.ordem else ""), lambda k=k: aplicar(k))
                 for k, r in ORDENS.items()]
        self.abrir_painel("Ordenar biblioteca", itens, aviso="Favoritos continuam primeiro")

    # ---------- tamanho do menu ----------
    def escolher_tamanho(self):
        def aplicar(valor):
            self.escala = valor
            self.salvar_config()
            self.limpar_cache()
            self.escolher_tamanho()

        itens = [(f"{v}%" + ("  (atual)" if v == self.escala else ""), lambda v=v: aplicar(v))
                 for v in TAMANHOS]
        itens.append(("Concluir", self.fechar_painel))
        self.abrir_painel("Tamanho do menu", itens, voltar=self.fechar_painel)
        self.painel["sel"] = TAMANHOS.index(self.escala)

    def ajustar(self, rect):
        e = self.escala / 100
        x, y, w, h = rect
        cx, cy = self.L / 2, self.A / 2
        return pygame.Rect(round(cx + (x - cx) * e), round(cy + (y - cy) * e),
                           max(1, round(w * e)), max(1, round(h * e)))

    # ---------- ações ----------
    def _agendar_fundo_pos_rolagem(self):
        self._timer_fundo = None
        if not self.visivel or not self.jogos:
            return
        w, h = self.tamanho_capa()
        e = self.escala / 100
        self.agendar_precarregamento(self.L, self.A, int(w * e), int(h * e),
                                     (int(w * 1.18 * e), int(h * 1.18 * e)),
                                     incluir_fundos=True)
        self._sujo = True

    def mover(self, passo):
        self.marcar_sujo()
        if self.painel:
            self.mover_painel(passo, 0)
        elif self.jogos and not self.confirmando:
            novo = (self.sel + passo) % len(self.jogos)
            if novo != self.sel + passo:
                self.camera = float(novo)
            self.sel = novo
            w, h = self.tamanho_capa()
            e = self.escala / 100
            # Durante a navegação rápida, prioriza apenas as capas para evitar engasgos
            self.agendar_precarregamento(self.L, self.A, int(w * e), int(h * e),
                                         (int(w * 1.18 * e), int(h * 1.18 * e)),
                                         incluir_fundos=False)
            if self._timer_fundo:
                self.root.after_cancel(self._timer_fundo)
            self._timer_fundo = self.root.after(120, self._agendar_fundo_pos_rolagem)

    def menu_opcoes(self):
        super().menu_opcoes()
        if self.painel:
            extras = []
            if self.jogos:
                favorito = self.jogos[self.sel].get("favorito")
                extras = [("Tirar dos favoritos" if favorito else "Favoritar",
                           self.alternar_favorito),
                          ("Mover para categoria", self.mover_para)]
            extras.append(("Nova categoria", self.nova_categoria))
            if self.categorias:
                extras.append(("Gerenciar categorias", self.gerenciar_categorias))
            extras.append((f"Ordenar: {ORDENS[self.ordem]}", self.escolher_ordem))
            self.painel["itens"][:0] = extras
            self.painel["itens"] = [i for i in self.painel["itens"] if i[0] != "Taxa de quadros"]
            fim = len(self.painel["itens"]) - 1
            self.painel["itens"].insert(fim, (
                f"Tamanho do menu: {self.escala}%", self.escolher_tamanho))
            self.painel["itens"].insert(fim + 1, (
                "Seletor de arquivos: " + ("Windows" if self.seletor == "windows" else "Menu"),
                self.escolher_seletor))
            self.marcar_sujo()

    def alternar_legendas(self):
        if not self.painel:
            self.legendas = not self.legendas
            self.subida = 1.0
            self.salvar_config()
            self.marcar_sujo()

    def trocar_tema(self):
        if not self.painel:
            self.tema = "escuro" if self.tema == "claro" else "claro"
            self.salvar_config()
            self.limpar_cache()

    # ---------- teclado e mouse ----------
    def processar_eventos(self):
        if not self.visivel:
            pygame.event.pump()
            return
        if self.mouse_ate and time.perf_counter() > self.mouse_ate:
            self.mouse_ate = 0.0
            pygame.mouse.set_visible(False)
        for e in pygame.event.get():
            if self.encerrando:
                return
            if e.type == pygame.WINDOWCLOSE:
                self.esconder()
            elif e.type == pygame.MOUSEMOTION and (e.rel[0] or e.rel[1]):
                self.ultima_atividade = time.monotonic()
                pygame.mouse.set_visible(True)
                self.mouse_ate = time.perf_counter() + 3
            elif e.type == pygame.TEXTINPUT and self.digitando():
                self.marcar_sujo()
                self.painel["texto"] = (self.painel["texto"] + e.text)[:60]
            elif e.type == pygame.KEYDOWN:
                self.marcar_sujo()
                self.tecla(e)

    def digitando(self):
        return bool(self.painel) and self.painel["tipo"] == "teclado"

    def tecla(self, e):
        k = e.key
        if k == pygame.K_q and e.mod & pygame.KMOD_CTRL:
            self.encerrar()
        elif k == pygame.K_ESCAPE:
            self.voltar()
        elif self.digitando() and k == pygame.K_BACKSPACE:
            self.painel["texto"] = self.painel["texto"][:-1]
        elif self.digitando() and k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.painel["linha"], self.painel["coluna"] = len(TECLAS) - 1, 3
            self.teclar()
        elif k in (pygame.K_LEFT, pygame.K_RIGHT):
            self.mover(-1 if k == pygame.K_LEFT else 1)
        elif k in (pygame.K_UP, pygame.K_DOWN):
            self.mover_vertical(-1 if k == pygame.K_UP else 1)
        elif self.digitando():
            return
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.confirmar()
        elif self.confirmando or self.painel:
            return
        elif k in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self.trocar_aba(-1 if k == pygame.K_PAGEUP else 1)
        elif k == pygame.K_v:
            self.alternar_favorito()
        elif k == pygame.K_o:
            self.menu_opcoes()
        elif k == pygame.K_t:
            self.trocar_tema()
        elif k == pygame.K_h:
            self.alternar_legendas()
        elif k == pygame.K_INSERT:
            self.adicionar_pelo_menu()
        elif self.jogos:
            if k == pygame.K_F2:
                self.teclado()
            elif k == pygame.K_c:
                self.trocar_imagem("capa")
            elif k == pygame.K_f:
                self.trocar_imagem("fundo")
            elif k == pygame.K_F3:
                self.tirar_fundo()
            elif k == pygame.K_DELETE:
                self.perguntar_remocao()

    # ---------- texturas ----------
    def textura(self, chave, criar):
        if chave in self.texturas:
            self.texturas.move_to_end(chave)
            return self.texturas[chave]
        imagem = criar()
        t = None
        if imagem is not None:
            if not isinstance(imagem, pygame.Surface):
                imagem = pygame.image.frombytes(imagem.tobytes(), imagem.size, "RGBA")
            t = Texture.from_surface(self.tela_gpu, imagem)
            t.blend_mode = 1
            self.pixels_texturas += t.width * t.height
        self.texturas[chave] = t
        while (self.pixels_texturas > 10_000_000 and len(self.texturas) > 24) or len(self.texturas) > 200:
            _, velha = self.texturas.popitem(last=False)
            if velha:
                self.pixels_texturas -= velha.width * velha.height
        return t

    def cores(self):
        return [pygame.Color(c) for c in TEMAS[self.tema]]

    def tamanho_capa(self):
        h = int(self.A * .42)
        return int(h * 2 / 3), h

    def _cartao_placeholder(self, nome, gw, gh):
        _, cartao, _, cor, _ = TEMAS[self.tema]
        img = arredondar(Image.new("RGB", (gw, gh), cartao), gw // 16)
        sup = pygame.image.frombytes(img.tobytes(), img.size, "RGBA")
        txt = self.fonte(.026, True).render(nome[:24], True, pygame.Color(cor))
        sup.blit(txt, txt.get_rect(center=(gw // 2, gh // 2)))
        return sup

    def capa_gpu(self, jogo):
        w, h = self.tamanho_capa()
        e = self.escala / 100
        gw, gh = int(w * 1.18 * e), int(h * 1.18 * e)
        capa = jogo.get("capa")
        chave_tex = ("capa", capa or jogo["nome"], self.tema)
        if chave_tex in self.texturas:
            self.texturas.move_to_end(chave_tex)
            return self.texturas[chave_tex]

        if not capa:
            return self.textura(chave_tex, lambda: self._cartao_placeholder(jogo["nome"], gw, gh))

        caminho = caminho_da_capa(capa)
        chave_pil = (caminho, gw, gh)
        with self.pil_lock:
            tem_pil = chave_pil in self.pil_cache
            pil_img = self.pil_cache.pop(chave_pil, None)

        if tem_pil:
            return self.textura(
                chave_tex, lambda: pil_img if pil_img is not None else self._cartao_placeholder(jogo["nome"], gw, gh))

        # Nunca bloqueia o quadro com leitura/redimensionamento síncrono: delega ao worker
        self._aguardando_texturas = True
        self._enfileirar_pil((chave_pil, "capa", caminho, gw, gh), urgente=True)
        return self.textura(("placeholder", jogo["nome"], self.tema),
                            lambda: self._cartao_placeholder(jogo["nome"], gw, gh))

    def fundo_gpu(self, jogo):
        arte = jogo.get("fundo")
        if not arte:
            return None
        chave_tex = ("fundo", arte, self.tema)
        if chave_tex in self.texturas:
            self.texturas.move_to_end(chave_tex)
            return self.texturas[chave_tex]

        caminho = caminho_da_capa(arte)
        chave_pil = ("fundo", caminho, self.L, self.A, self.tema)
        with self.pil_lock:
            tem_pil = chave_pil in self.pil_cache
            pil_img = self.pil_cache.pop(chave_pil, None)

        if tem_pil:
            return self.textura(chave_tex, lambda: pil_img)

        self._aguardando_texturas = True
        self._enfileirar_pil((chave_pil, "fundo", caminho, self.L, self.A, self.tema), urgente=True)
        return None

    def fonte(self, px, negrito=False):
        chave = (max(11, int(self.A * px * self.escala / 100)), negrito)
        if chave not in self.fontes:
            self.fontes[chave] = pygame.font.SysFont("segoeui", chave[0], bold=negrito)
        return self.fontes[chave]

    def escrever(self, x, y, texto, px, cor=None, negrito=False, ancora="center", largura=.9):
        cor = cor or self.cores()[3]
        t = self.textura(("texto", texto, px, tuple(cor), negrito),
                         lambda: self.fonte(px, negrito).render(texto or " ", True, cor))
        w, h = t.width, t.height
        limite = self.L * largura * self.escala / 100
        if w > limite:
            w, h = int(limite), int(h * limite / w)
        r = pygame.Rect(0, 0, w, h)
        setattr(r, ancora, self.ajustar((x, y, 1, 1)).topleft)
        t.draw(dstrect=r)

    def caixa(self, rect, cor, raio, alfa=255):
        r = self.ajustar(rect)
        t = self.textura(("caixa", r.size, tuple(cor), raio), lambda: arredondar(
            Image.new("RGB", r.size, tuple(cor)[:3]), raio))
        t.alpha = alfa
        t.draw(dstrect=r)

    def estrela(self, rect):
        r = self.ajustar(rect)

        def criar():
            lado = r.w * 2
            c, pontos = lado / 2, []
            for i in range(10):
                raio = lado * (.34 if i % 2 == 0 else .145)
                ang = math.radians(-90 + i * 36)
                pontos.append((c + raio * math.cos(ang), c + raio * math.sin(ang)))
            img = Image.new("RGBA", (lado, lado), (255, 200, 61, 0))
            ImageDraw.Draw(img).polygon(pontos, fill=(255, 200, 61, 255))
            return img.resize(r.size, Image.LANCZOS)

        self.textura(("estrela", r.size), criar).draw(dstrect=r)

    def sombra_gpu(self):
        w, h = self.tamanho_capa()
        gw, gh = int(w * 1.18), int(h * 1.18)
        m = int(self.A * .05)

        def criar():
            alfa = Image.new("L", (gw + 2 * m, gh + 2 * m), 0)
            ImageDraw.Draw(alfa).rounded_rectangle((m, m, m + gw, m + gh), gw // 16, fill=120)
            img = Image.new("RGBA", alfa.size, (0, 0, 0, 0))
            img.putalpha(alfa.filter(ImageFilter.GaussianBlur(m / 2.5)))
            return img

        return self.textura(("sombra",), criar), m

    # ---------- desenho ----------
    def quadro(self):
        if not self.visivel or self.tela_gpu is None or self.encerrando:
            return
        minuto = time.strftime("%H:%M")
        if minuto != self.ultimo_minuto_gpu:
            self._sujo = True
        if not self._sujo and not self.esta_animando():
            self.instante = time.perf_counter()
            return

        self._sujo = False
        self._aguardando_texturas = False
        agora = time.perf_counter()
        dt, self.instante = min(.05, agora - self.instante), agora
        suave = lambda v, alvo, r: alvo + (v - alvo) * math.exp(-r * dt)
        self.camera = suave(self.camera, self.sel, 14)
        if abs(self.camera - self.sel) <= 0.001:
            self.camera = float(self.sel)
        self.subida = suave(self.subida, 0.0, 14)
        if self.subida <= 0.001:
            self.subida = 0.0
        self.mistura = min(1.0, self.mistura + dt / .35)

        fundo_cor, cartao, destaque, cor, apagado = self.cores()
        L, A, tela = self.L, self.A, self.tela_gpu
        tela.draw_color = fundo_cor
        tela.clear()
        fundo = self.fundo_gpu(self.jogos[self.sel]) if self.jogos else None
        if fundo is not self.fundo_atual:
            self.fundo_anterior, self.fundo_atual, self.mistura = self.fundo_atual, fundo, 0.0
        if self.fundo_anterior and self.mistura < 1:
            self.fundo_anterior.alpha = 255 if fundo else int(255 * (1 - self.mistura))
            self.fundo_anterior.draw(dstrect=(0, 0, L, A))
        if fundo:
            fundo.alpha = int(255 * self.mistura)
            fundo.draw(dstrect=(0, 0, L, A))
            apagado = cor

        self.ultimo_minuto_gpu = minuto
        self.escrever(L * .965, A * .065, self.ultimo_minuto_gpu, .028, apagado,
                      ancora="midright")
        if not (self.confirmando or self.painel):
            self.desenhar_abas(cartao, destaque, apagado)

        if self.confirmando:
            self.escrever(L / 2, A * .42, f"Deseja encerrar {self.nome_alvo}?", .06, negrito=True)
            self.escrever(L / 2, A * .55, "O progresso não salvo pode ser perdido.", .033, apagado)
            self.escrever(L / 2, A * .68, "A  sim, encerrar        B  não, voltar", .037, destaque)
        elif self.painel:
            self.painel_gpu(cartao, destaque, cor, apagado)
        elif not self.jogos:
            vazio = ("Nenhum jogo ainda. Aperte Start ou Insert." if self.aba == TODOS else
                     "Nada aqui ainda. Em Todos, aperte Start sobre um jogo para trazê-lo.")
            self.escrever(L / 2, A / 2, vazio, .032, apagado)
        else:
            self.fileira(dt, suave, cartao, destaque, apagado)
        tela.present()

    def desenhar_abas(self, cartao, destaque, apagado):
        L, A, e = self.L, self.A, self.escala / 100
        abas = self.abas()
        atual = abas.index(self.aba)
        alt, folga = A * .048, A * .008
        largura = lambda n: self.fonte(.022, n == self.aba).size(n)[0] / e + A * .034
        primeira = 0
        while primeira < atual and sum(largura(n) + folga for n in abas[primeira:atual + 1]) > L * .8:
            primeira += 1
        x = L * .035
        for nome in abas[primeira:]:
            w = largura(nome)
            if x + w > L * .87:
                break
            ativa = nome == self.aba
            if ativa:
                self.caixa((x, A * .065 - alt / 2, w, alt), destaque, int(alt * e) // 2)
            self.escrever(x + w / 2, A * .065, nome, .022,
                          pygame.Color("white") if ativa else apagado, ativa)
            x += w + folga

    def fileira(self, dt, suave, cartao, destaque, apagado):
        L, A = self.L, self.A
        w, h = self.tamanho_capa()
        passo, extra = w + A * .035, w * .09
        base = L * .035 + w * .59 + passo * min(1.0, max(0.0, self.camera))
        sombra, margem = self.sombra_gpu()
        sobra = L * (100 / self.escala - 1) / 2
        for i, jogo in enumerate(self.jogos):
            alvo_z = 1.0 if i == self.sel else 0.0
            if i not in self.zoom and alvo_z == 0.0:
                z = 0.0
            else:
                z = suave(self.zoom.get(i, alvo_z), alvo_z, 16)
                if z <= 0.002 and alvo_z == 0.0:
                    self.zoom.pop(i, None)
                    z = 0.0
                else:
                    if z >= 0.998 and alvo_z == 1.0:
                        z = 1.0
                    self.zoom[i] = z
            desvio = i - self.camera
            x = base + desvio * passo + extra * max(-1.0, min(1.0, desvio))
            if x < -passo - sobra or x > L + passo + sobra:
                continue
            cw, ch = w * (1 + .18 * z), h * (1 + .18 * z)
            r = pygame.Rect(round(x - cw / 2), round(A * .47 - ch / 2), round(cw), round(ch))
            escala = cw / (w * 1.18)
            if z > .01:
                sombra.alpha = int(255 * z)
                sombra.draw(dstrect=self.ajustar(r.inflate(2 * margem * escala, 2 * margem * escala)
                                         .move(0, round(A * .018 * z))))
            self.capa_gpu(jogo).draw(dstrect=self.ajustar(r))
            if z > .01:
                folga, esp = max(6, int(A * .011)), max(3, int(A * .005))
                gw, gh = int(w * 1.18) + 2 * folga, int(h * 1.18) + 2 * folga
                aro = self.textura(("aro", self.tema), lambda: anel(
                    gw, gh, tuple(destaque)[:3], esp, gw // 16))
                aro.alpha = int(255 * z)
                aro.draw(dstrect=self.ajustar(r.inflate(2 * folga * escala, 2 * folga * escala)))
            if jogo.get("favorito"):
                d = int(A * .038)
                marca_fav = pygame.Rect(r.left + 8, r.top + 8, d, d)
                self.caixa(marca_fav, pygame.Color("#14161c"), d // 2, 190)
                self.estrela(marca_fav)
            if jogo["caminho"] in self.sumidos:
                d = int(A * .045)
                selo = pygame.Rect(r.right - d - 8, r.top + 8, d, d)
                self.caixa(selo, pygame.Color("#e0453a"), d // 2)
                self.escrever(*selo.center, "!", .03, pygame.Color("white"), True)

        jogo = self.jogos[self.sel]
        self.escrever(L / 2, A * .822, jogo["nome"], .046, negrito=True)
        if jogo["caminho"] in self.sumidos:
            self.escrever(L / 2, A * .873, "Arquivo não encontrado  ·  A para localizar", .021,
                          pygame.Color("#e0453a"))
        elif jogo.get("ultimo"):
            self.escrever(L / 2, A * .873, f"Jogado {ha_quanto_tempo(jogo['ultimo'])}",
                          .021, apagado)
        total, largura = len(self.jogos), L * .12
        esp = max(3, int(A * .005))
        parte = max(largura / total, esp * 3)
        x0, y = L / 2 - largura / 2, int(A * .912)
        self.caixa((x0, y, largura, esp), cartao, esp // 2)
        marca = (largura - parte) * min(1.0, max(0.0, self.camera / max(1, total - 1)))
        self.caixa((x0 + marca, y, parte, esp), destaque, esp // 2)
        if self.legendas:
            self.escrever(L / 2, A * .957 + A * .08 * self.subida,
                          "A jogar   B voltar   L1 R1 categorias   Start opções   "
                          "X ocultar   Y tema", .018, apagado)

    def painel_gpu(self, cartao, destaque, cor, apagado):
        L, A, p = self.L, self.A, self.painel
        branco = pygame.Color("white")

        def botao(x, y, w, h, rotulo, ativo, px):
            self.caixa((x - w // 2, y - h // 2, w, h), destaque if ativo else cartao, h // 4)
            self.escrever(x, y, rotulo, px, branco if ativo else cor, ativo,
                          largura=(w - 12) / L)

        if p["tipo"] == "teclado":
            self.escrever(L / 2, A * .22, p["titulo"], .052, negrito=True)
            self.escrever(L / 2, A * .33, p["texto"] + "|", .042, destaque)
            lado = int(A * .075)
            for n, linha in enumerate(TECLAS):
                bw = int(lado * (2.4 if n == len(LETRAS) else 1))
                inicio = L / 2 - (len(linha) - 1) * (bw + 8) / 2
                for c, tecla in enumerate(linha):
                    rotulo = tecla.upper() if p["maiusculas"] and len(tecla) == 1 else tecla
                    botao(int(inicio + c * (bw + 8)), int(A * .45 + n * (lado + 8)), bw, lado,
                          rotulo, (n, c) == (p["linha"], p["coluna"]), .03)
            self.escrever(L / 2, A * .94, "A digitar  ·  X apagar  ·  B cancelar", .022, apagado)
            return
        self.escrever(L / 2, A * .17, p["titulo"][:60], .048, negrito=True)
        if p["aviso"]:
            self.escrever(L / 2, A * .235, p["aviso"][-90:], .021, apagado)
        primeiro = max(0, min(p["sel"] - 4, len(p["itens"]) - 9))
        for n, (rotulo, _) in enumerate(p["itens"][primeiro:primeiro + 9]):
            botao(L // 2, int(A * (.30 + n * .068)), int(L * .46), int(A * .058),
                  rotulo[:60], primeiro + n == p["sel"], .028)
        self.escrever(L / 2, A * .94, "A escolher  ·  B cancelar", .022, apagado)


if __name__ == "__main__":
    evento = _KERNEL32.CreateEventW(None, False, False, "LauncherControleAbrir")
    mutex = _KERNEL32.CreateMutexW(None, False, "LauncherControleJogos")
    if _KERNEL32.GetLastError() == 183:
        _KERNEL32.SetEvent(evento)
        sys.exit(0)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    app = LauncherGPU()
    app.pedido_abrir = evento
    if "--oculto" not in sys.argv:
        app.root.after(100, app.mostrar)
    app.iniciar()
