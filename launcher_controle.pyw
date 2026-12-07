## v1_teste code ##

import array
import collections
import ctypes
from ctypes import wintypes
import gc
import hashlib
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

os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
os.environ["SDL_RENDER_SCALE_QUALITY"] = "1"  # suaviza imagens redimensionadas

try:
    import pygame
    from pygame._sdl2 import controller
    from pygame._sdl2.video import Renderer, Texture
    import psutil
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageTk
except ImportError:
    messagebox.showerror("Launcher", "Instale as dependências:\npy -m pip install pygame-ce pillow psutil")
    sys.exit(1)

# Pré-configuração das APIs do Windows para evitar overhead repetido em loops
_USER32 = ctypes.windll.user32
_KERNEL32 = ctypes.windll.kernel32
_SHELL32 = ctypes.windll.shell32
_GDI32 = ctypes.windll.gdi32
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
_KERNEL32.GetCurrentProcess.restype = ctypes.c_void_p
_KERNEL32.SetProcessWorkingSetSize.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]

PASTA = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
ARQUIVO = os.path.join(PASTA, "jogos.json")
CONFIG = os.path.join(PASTA, "config.json")
PASTA_CAPAS = os.path.join(PASTA, "capas")
PASTA_CACHE = os.path.join(PASTA_CAPAS, ".cache")
LOG = os.path.join(PASTA, "launcher.log")

TEMAS = {"claro": ("#eef2f9", "#d5dfef", "#2563eb", "#111827", "#475569"),
         "escuro": ("#0b0e14", "#1b202c", "#4d82ff", "#f4f6fb", "#949db2")}

ESTILOS_CONSOLE = {
    "ps5": "Ondas Azul (PS3 / PS5)",
    "xbox": "Ondas Verde (Xbox)",
    "neutro": "Ondas Minimalista",
}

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
    with open(ARQUIVO + ".tmp", "w", encoding="utf-8") as f:
        json.dump(jogos, f, ensure_ascii=False, indent=2)
    os.replace(ARQUIVO + ".tmp", ARQUIVO)


TAMANHOS = (100, 90, 80, 70, 60)  # % do tamanho do menu
ORDENS = {"recentes": "Recentes", "nome": "Nome (A-Z)", "jogados": "Mais jogados"}


def carregar_config():
    config = {
        "tema": "escuro",
        "legendas": True,
        "fps": 60,
        "escala": 100,
        "categorias": [],
        "ordem": "recentes",
        "seletor": "menu",
        "estilo_console": "ps5",       # "ps5", "xbox" ou "neutro"
        "fundo_padrao": "",            # caminho relativo em capas/ ou "" para ondas padrão
        "sons": True,
    }
    try:
        with open(CONFIG, encoding="utf-8") as f:
            config.update(json.load(f))
    except (OSError, ValueError, TypeError):
        pass
    if config["tema"] not in TEMAS:
        config["tema"] = "escuro"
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
    if config.get("estilo_console") not in ESTILOS_CONSOLE:
        config["estilo_console"] = "ps5"
    if not isinstance(config.get("fundo_padrao"), str):
        config["fundo_padrao"] = ""
    config["sons"] = bool(config.get("sons", True))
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


# ---------- Ícone Nativo na Bandeja do Sistema (Win32 Shell_NotifyIconW) ----------
class _NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class _ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", wintypes.HBITMAP),
        ("hbmColor", wintypes.HBITMAP),
    ]


_WNDPROC_TRAY = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", _WNDPROC_TRAY),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


def _criar_hicon_controle():
    """Cria um ícone 32x32 de gamepad em memória para a bandeja do Windows."""
    try:
        tam = 32
        img = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 6, 30, 26), radius=8, fill=(52, 114, 245, 255))
        d.line((10, 12, 10, 20), fill=(255, 255, 255, 255), width=2)
        d.line((6, 16, 14, 16), fill=(255, 255, 255, 255), width=2)
        d.ellipse((20, 11, 23, 14), fill=(255, 255, 255, 255))
        d.ellipse((24, 15, 27, 18), fill=(255, 255, 255, 255))

        bgra = img.tobytes("raw", "BGRA")
        hbm_color = _GDI32.CreateBitmap(tam, tam, 1, 32, bgra)
        mask_bytes = bytes([0] * ((tam * tam) // 8))
        hbm_mask = _GDI32.CreateBitmap(tam, tam, 1, 1, mask_bytes)
        ii = _ICONINFO(True, 0, 0, hbm_mask, hbm_color)
        hicon = _USER32.CreateIconIndirect(ctypes.byref(ii))
        _GDI32.DeleteObject(hbm_color)
        _GDI32.DeleteObject(hbm_mask)
        if hicon:
            return hicon
    except Exception:
        pass
    return _USER32.LoadIconW(None, 32512)


class BandejaSistema:
    """Ícone discreto na bandeja do Windows com menu para abrir ou encerrar o launcher."""
    WM_TRAY = 0x0400 + 42
    WM_LBUTTONUP = 0x0202
    WM_RBUTTONUP = 0x0205
    WM_CONTEXTMENU = 0x007B
    WM_DESTROY = 0x0002
    NIM_ADD = 0x00000000
    NIM_DELETE = 0x00000002
    NIF_MESSAGE = 0x00000001
    NIF_ICON = 0x00000002
    NIF_TIP = 0x00000004
    TPM_RIGHTBUTTON = 0x0002
    TPM_RETURNCMD = 0x0100
    ID_ABRIR = 1001
    ID_SAIR = 1002

    def __init__(self, ao_abrir, ao_sair):
        self.ao_abrir = ao_abrir
        self.ao_sair = ao_sair
        self.hwnd = None
        self.hicon = None
        self._ativo = False
        self._wndproc_ref = None
        self._thread = threading.Thread(target=self._executar, daemon=True)
        self._thread.start()

    def _executar(self):
        try:
            _USER32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            _USER32.DefWindowProcW.restype = ctypes.c_ssize_t
            hinst = _KERNEL32.GetModuleHandleW(None)
            classe = f"LauncherControleTray_{os.getpid()}"

            def wndproc(hwnd, msg, wparam, lparam):
                if msg == self.WM_TRAY:
                    ev = lparam & 0xFFFF
                    if ev == self.WM_LBUTTONUP:
                        self.ao_abrir()
                    elif ev in (self.WM_RBUTTONUP, self.WM_CONTEXTMENU):
                        self._mostrar_menu(hwnd)
                    return 0
                if msg == self.WM_DESTROY:
                    _USER32.PostQuitMessage(0)
                    return 0
                return _USER32.DefWindowProcW(hwnd, msg, wparam, lparam)

            self._wndproc_ref = _WNDPROC_TRAY(wndproc)
            wc = _WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
            wc.lpfnWndProc = self._wndproc_ref
            wc.hInstance = hinst
            wc.lpszClassName = classe
            _USER32.RegisterClassExW(ctypes.byref(wc))

            self.hwnd = _USER32.CreateWindowExW(
                0, classe, "LauncherTray", 0, 0, 0, 0, 0, None, None, hinst, None
            )
            if not self.hwnd:
                return
            self.hicon = _criar_hicon_controle()
            nid = _NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP
            nid.uCallbackMessage = self.WM_TRAY
            nid.hIcon = self.hicon
            nid.szTip = "Meus Jogos - Launcher"
            _SHELL32.Shell_NotifyIconW(self.NIM_ADD, ctypes.byref(nid))
            self._ativo = True

            msg = wintypes.MSG()
            while _USER32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                _USER32.TranslateMessage(ctypes.byref(msg))
                _USER32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            pass

    def _mostrar_menu(self, hwnd):
        try:
            menu = _USER32.CreatePopupMenu()
            _USER32.AppendMenuW(menu, 0, self.ID_ABRIR, "Abrir Meus Jogos")
            _USER32.AppendMenuW(menu, 0x0800, 0, None)  # separador
            _USER32.AppendMenuW(menu, 0, self.ID_SAIR, "Encerrar Launcher")
            pt = wintypes.POINT()
            _USER32.GetCursorPos(ctypes.byref(pt))
            _USER32.SetForegroundWindow(hwnd)
            cmd = _USER32.TrackPopupMenu(
                menu, self.TPM_RIGHTBUTTON | self.TPM_RETURNCMD, pt.x, pt.y, 0, hwnd, None
            )
            _USER32.DestroyMenu(menu)
            if cmd == self.ID_ABRIR:
                self.ao_abrir()
            elif cmd == self.ID_SAIR:
                self.ao_sair()
        except Exception:
            pass

    def remover(self):
        if self._ativo and self.hwnd:
            self._ativo = False
            try:
                nid = _NOTIFYICONDATAW()
                nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
                nid.hWnd = self.hwnd
                nid.uID = 1
                _SHELL32.Shell_NotifyIconW(self.NIM_DELETE, ctypes.byref(nid))
            except Exception:
                pass
            try:
                _USER32.PostMessageW(self.hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:
                pass


# ---------- Sintetizador Moderno de Sons (Estéreo, FM Suave + Sub-bass) ----------
class GerenciadorSons:
    """Sintetiza efeitos sonoros orgânicos e modernos estilo console atual (PS5 / Switch)."""

    def __init__(self, ativo=True):
        self.ativo = ativo
        self.sons = {}
        self._pronto = False
        self._lock = threading.Lock()

    def _garantir_mixer(self):
        if not self.ativo:
            return False
        with self._lock:
            if self._pronto and pygame.mixer.get_init():
                return True
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)
                if not self.sons:
                    self._construir_sons()
                self._pronto = True
                return True
            except pygame.error:
                self._pronto = False
                return False

    def preaquecer(self):
        """Inicializa o áudio em segundo plano para nunca engasgar na primeira interação."""
        if self.ativo and not self._pronto:
            threading.Thread(target=self._garantir_mixer, daemon=True).start()

    def _sintetizar_estereo(self, duracao, fn_amostra, volume=0.32, corte_lp=0.34):
        """Gera áudio estéreo 16-bit com filtragem passa-baixa para timbre quente e aveludado."""
        taxa = 44100
        total = int(taxa * duracao)
        buf = array.array("h")
        ataque = max(1, int(taxa * 0.012))
        l_filt = 0.0
        r_filt = 0.0
        for i in range(total):
            t = i / taxa
            p = i / total
            env_in = math.sin(min(1.0, i / ataque) * (math.pi / 2))
            env_out = math.cos(p * (math.pi / 2)) ** 1.65
            env = env_in * env_out

            esq, dir_ = fn_amostra(t, p)
            l_filt += corte_lp * (esq - l_filt)
            r_filt += corte_lp * (dir_ - r_filt)

            sl = max(-32767, min(32767, int(l_filt * env * volume * 32767)))
            sr = max(-32767, min(32767, int(r_filt * env * volume * 32767)))
            buf.append(sl)
            buf.append(sr)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def _construir_sons(self):
        def som_mover(t, p):
            mod = math.sin(2 * math.pi * 560 * t) * (0.40 * math.exp(-38 * t))
            corpo = math.sin(2 * math.pi * (285 + 50 * p) * t + mod) * 0.72
            sub = math.sin(2 * math.pi * (92 - 30 * p) * t) * math.exp(-42 * t) * 0.42
            s = corpo + sub
            return s * 0.96, s * 1.04

        self.sons["mover"] = self._sintetizar_estereo(0.055, som_mover, volume=0.25, corte_lp=0.32)

        def som_aba(t, p):
            f1 = 330.0 + 65.0 * (p ** 0.7)
            f2 = 495.0 + 97.5 * (p ** 0.7)
            w1 = math.sin(2 * math.pi * f1 * t) * 0.55
            w2 = math.sin(2 * math.pi * f2 * t) * 0.35
            sub = math.sin(2 * math.pi * 108.0 * t) * math.exp(-26 * t) * 0.25
            return (w1 * 1.05 + w2 * 0.85 + sub), (w1 * 0.85 + w2 * 1.05 + sub)

        self.sons["aba"] = self._sintetizar_estereo(0.11, som_aba, volume=0.25, corte_lp=0.30)

        def som_confirmar(t, p):
            mod = math.sin(2 * math.pi * 587.33 * t) * (0.28 * math.exp(-16 * t))
            n1 = math.sin(2 * math.pi * 293.66 * t + mod) * 0.48
            n2 = math.sin(2 * math.pi * 440.00 * t) * 0.36 * min(1.0, p * 4.0)
            n3 = math.sin(2 * math.pi * 659.25 * t) * 0.22 * min(1.0, p * 2.8)
            sub = math.sin(2 * math.pi * (82.0 - 18.0 * p) * t) * math.exp(-20 * t) * 0.38
            return (n1 + n2 * 1.08 + n3 * 0.92 + sub), (n1 + n2 * 0.92 + n3 * 1.08 + sub)

        self.sons["confirmar"] = self._sintetizar_estereo(0.22, som_confirmar, volume=0.29, corte_lp=0.33)

        def som_voltar(t, p):
            curva = 1.0 - math.exp(-6.5 * p)
            fase1 = 2 * math.pi * (415.30 * t - 138.0 * (t - (1.0 - math.exp(-6.5 * p)) / 6.5 * 0.24))
            fase2 = 2 * math.pi * (622.25 * t - 207.0 * (t - (1.0 - math.exp(-6.5 * p)) / 6.5 * 0.24))
            n1 = math.sin(fase1) * 0.56
            n2 = math.sin(fase2) * 0.24 * (1.0 - curva * 0.6)
            sub = math.sin(2 * math.pi * (98.0 - 24.0 * curva) * t) * math.exp(-18 * t) * 0.34
            return (n1 + n2 * 1.05 + sub), (n1 + n2 * 0.95 + sub)

        self.sons["voltar"] = self._sintetizar_estereo(0.24, som_voltar, volume=0.26, corte_lp=0.29)

        def som_abrir_jogo(t, p):
            swell = math.sin(min(1.0, p * 2.1) * (math.pi / 2))
            sub = math.sin(2 * math.pi * (65.41 + 6.0 * p) * t) * 0.44
            g1 = math.sin(2 * math.pi * 146.83 * t) * 0.34
            g2 = math.sin(2 * math.pi * 220.00 * t) * 0.30 * swell
            g3 = math.sin(2 * math.pi * 329.63 * t) * 0.24 * swell
            g4 = math.sin(2 * math.pi * 369.99 * t) * 0.18 * (swell ** 1.35)
            esq = sub + g1 + g2 * 1.12 + g3 * 0.88 + g4 * 1.05
            dir_ = sub + g1 + g2 * 0.88 + g3 * 1.12 + g4 * 0.95
            return esq, dir_

        self.sons["abrir_jogo"] = self._sintetizar_estereo(0.56, som_abrir_jogo, volume=0.33, corte_lp=0.27)

        def som_aviso(t, p):
            pulso = math.sin(min(1.0, p / 0.42) * math.pi) if p < 0.42 else math.sin(min(1.0, (p - 0.45) / 0.55) * math.pi)
            w = math.sin(2 * math.pi * 246.94 * t) * 0.60 + math.sin(2 * math.pi * 123.47 * t) * 0.36
            s = w * max(0.0, pulso)
            return s, s

        self.sons["aviso"] = self._sintetizar_estereo(0.20, som_aviso, volume=0.25, corte_lp=0.28)

    def tocar(self, nome):
        if not self.ativo:
            return
        if self._garantir_mixer():
            som = self.sons.get(nome)
            if som:
                try:
                    som.play()
                except pygame.error:
                    pass

    def dormir(self):
        """Libera recursos de áudio quando o launcher vai para segundo plano."""
        with self._lock:
            self.sons.clear()
            self._pronto = False
            try:
                if pygame.mixer.get_init():
                    pygame.mixer.quit()
            except pygame.error:
                pass


# ---------- Processamento de Imagens, Cache em Disco e Fundo Estático ----------
_MASCARAS = collections.OrderedDict()
_MASCARAS_LOCK = threading.Lock()
_LUTS_FUNDO = {}


def _caminho_cache_disco(caminho, tag):
    """Retorna o caminho de miniatura pré-processada em capas/.cache/ para abertura instantânea."""
    try:
        st = os.stat(caminho)
        chave = f"{os.path.abspath(caminho)}|{st.st_mtime_ns}|{st.st_size}|{tag}".encode("utf-8")
        digest = hashlib.blake2b(chave, digest_size=12).hexdigest()
        return os.path.join(PASTA_CACHE, f"{digest}.webp")
    except OSError:
        return None


def _ler_cache_disco(caminho_cache, modo="RGBA"):
    if not caminho_cache or not os.path.isfile(caminho_cache):
        return None
    try:
        with Image.open(caminho_cache) as img:
            return img.convert(modo)
    except Exception:
        return None


def _gravar_cache_disco(caminho_cache, imagem, qualidade=90):
    if not caminho_cache or imagem is None:
        return
    try:
        os.makedirs(PASTA_CACHE, exist_ok=True)
        tmp = f"{caminho_cache}.{threading.get_ident()}.tmp"
        imagem.save(tmp, "WEBP", quality=qualidade, method=0)
        os.replace(tmp, caminho_cache)
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def arredondar(imagem, raio):
    """Cantos arredondados e suaves com máscara reutilizada por dimensão."""
    w, h = imagem.size
    chave = (w, h, raio)
    with _MASCARAS_LOCK:
        mascara = _MASCARAS.get(chave)
        if mascara is not None:
            _MASCARAS.move_to_end(chave)
    if mascara is None:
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
        if tema == "claro":
            r0, g0, b0 = 242, 246, 252
            peso_arte = 0.34
        else:
            hex_cor = TEMAS[tema][0].lstrip("#")
            r0, g0, b0 = (int(hex_cor[i:i + 2], 16) for i in (0, 2, 4))
            peso_arte = 0.45
        peso_base = 1.0 - peso_arte
        lut = ([int(v * peso_arte + r0 * peso_base + 0.5) for v in range(256)] +
               [int(v * peso_arte + g0 * peso_base + 0.5) for v in range(256)] +
               [int(v * peso_arte + b0 * peso_base + 0.5) for v in range(256)])
        _LUTS_FUNDO[tema] = lut
    return lut


def preparar_capa_pil(caminho, w, h):
    cache_path = _caminho_cache_disco(caminho, f"capa_{w}x{h}")
    em_disco = _ler_cache_disco(cache_path, "RGBA")
    if em_disco is not None:
        return em_disco
    try:
        with Image.open(caminho) as img:
            img.draft("RGB", (w * 2, h * 2))
            rgb = img.convert("RGB")
        if rgb.width > w * 2 or rgb.height > h * 2:
            rgb.thumbnail((w * 2, h * 2), Image.BILINEAR)
        ajustada = ImageOps.fit(rgb, (w, h), method=Image.LANCZOS)
        resultado = arredondar(ajustada, w // 16)
        _gravar_cache_disco(cache_path, resultado, qualidade=92)
        return resultado
    except Exception:
        return None


def preparar_fundo_pil(caminho, w, h, tema, rgba=False):
    escala = min(1.0, 1280 / max(1, w), 720 / max(1, h))
    tw, th = max(1, int(w * escala)), max(1, int(h * escala))
    cache_path = _caminho_cache_disco(caminho, f"fundo_{tw}x{th}_{tema}")
    em_disco = _ler_cache_disco(cache_path, "RGBA" if rgba else "RGB")
    if em_disco is not None:
        return em_disco
    try:
        with Image.open(caminho) as img:
            img.draft("RGB", (tw * 2, th * 2))
            rgb = img.convert("RGB")
        if rgb.width > tw * 2 or rgb.height > th * 2:
            rgb.thumbnail((tw * 2, th * 2), Image.BILINEAR)
        arte = ImageOps.fit(rgb, (tw, th), method=Image.BILINEAR)
        resultado = arte.point(lut_tema(tema))
        _gravar_cache_disco(cache_path, resultado, qualidade=88)
        return resultado.convert("RGBA") if rgba else resultado
    except Exception:
        return None


def _paleta_ondas(tema, estilo):
    if tema == "escuro":
        if estilo == "ps5":
            return (8, 13, 26), (16, 28, 56), (34, 92, 210), (115, 185, 255)
        if estilo == "xbox":
            return (8, 17, 12), (14, 34, 22), (24, 128, 60), (96, 220, 132)
        return (11, 14, 21), (20, 26, 38), (56, 70, 98), (150, 170, 205)
    else:
        if estilo == "ps5":
            return (238, 244, 253), (218, 231, 250), (120, 170, 245), (42, 108, 228)
        if estilo == "xbox":
            return (237, 247, 240), (214, 237, 222), (110, 195, 140), (28, 148, 72)
        return (240, 243, 249), (222, 228, 240), (155, 168, 192), (82, 98, 128)


def gerar_fundo_console_estatico(tema, estilo, w=1280, h=720):
    """Fundo estático em alta definição com ondas suaves de seda."""
    cor_topo, cor_base, cor_seda, cor_brilho = _paleta_ondas(tema, estilo)
    escuro = tema == "escuro"
    fase = 0.95

    grad = Image.new("RGB", (1, h))
    px = []
    for y in range(h):
        t = y / max(1, h - 1)
        s = t * t * (3.0 - 2.0 * t)
        r = int(cor_topo[0] + (cor_base[0] - cor_topo[0]) * s)
        g = int(cor_topo[1] + (cor_base[1] - cor_topo[1]) * s)
        b = int(cor_topo[2] + (cor_base[2] - cor_topo[2]) * s)
        px.append((r, g, b))
    grad.putdata(px)
    img = grad.resize((w, h), Image.BILINEAR).convert("RGBA")

    luz = Image.new("RGBA", (w // 2, h // 2), (0, 0, 0, 0))
    dl = ImageDraw.Draw(luz)
    dl.ellipse((int(w * 0.05), -int(h * 0.12), int(w * 0.48), int(h * 0.34)),
               fill=(*cor_seda, 52 if escuro else 58))
    luz = luz.filter(ImageFilter.GaussianBlur(radius=max(24, w // 14))).resize((w, h), Image.BILINEAR)
    img = Image.alpha_composite(img, luz)

    passos = 320
    xs = [w * i / passos for i in range(passos + 1)]
    camadas = [
        (0.54, 0.068, 0.022, 1.0, 2.0, 1.0, 0.0, 42 if escuro else 46, 95 if escuro else 105),
        (0.61, 0.055, 0.018, 1.0, 1.5, -1.0, 1.35, 34 if escuro else 38, 115 if escuro else 125),
        (0.68, 0.044, 0.015, 1.5, 2.5, 1.0, 2.70, 26 if escuro else 30, 85 if escuro else 95),
    ]

    for y0, a1, a2, f1, f2, df, off, alfa_corpo, alfa_fio in camadas:
        pts = []
        for x in xs:
            u = x / w
            y = h * (
                y0
                + a1 * math.sin(u * 2.0 * math.pi * f1 + df * fase + off)
                + a2 * math.cos(u * 2.0 * math.pi * f2 - df * fase * 0.5 + off * 0.7)
            )
            pts.append((x, y))

        fita = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dfita = ImageDraw.Draw(fita)
        for desloc_y, a_fator in ((0, 0.55), (h * 0.028, 0.35), (h * 0.065, 0.20)):
            poly = [(0.0, float(h))] + [(x, y + desloc_y) for x, y in pts] + [(float(w), float(h))]
            dfita.polygon(poly, fill=(*cor_seda, int(alfa_corpo * a_fator)))

        dfita.line(pts, fill=(*cor_seda, int(alfa_fio * 0.45)), width=max(4, h // 110))
        dfita.line(pts, fill=(*cor_brilho, alfa_fio), width=max(2, h // 260))

        fita = fita.filter(ImageFilter.GaussianBlur(radius=1.1))
        img = Image.alpha_composite(img, fita)

    return img


def _bezier_cubica(p0, p1, p2, p3, passos=28):
    pts = []
    for i in range(1, passos + 1):
        t = i / passos
        mt = 1.0 - t
        mt2 = mt * mt
        t2 = t * t
        x = mt2 * mt * p0[0] + 3.0 * mt2 * t * p1[0] + 3.0 * mt * t2 * p2[0] + t2 * t * p3[0]
        y = mt2 * mt * p0[1] + 3.0 * mt2 * t * p1[1] + 3.0 * mt * t2 * p2[1] + t2 * t * p3[1]
        pts.append((x, y))
    return pts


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


def liberar_memoria_windows():
    """Solicita ao Windows a compactação do working set quando o app está em segundo plano."""
    try:
        proc = _KERNEL32.GetCurrentProcess()
        _KERNEL32.SetProcessWorkingSetSize(proc, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
    except Exception:
        pass


TODOS, FAVORITOS = "Todos", "Favoritos"


class Launcher:
    def __init__(self, usar_canvas_tk=True):
        self.biblioteca = carregar()     # todos os jogos
        importar_capas(self.biblioteca)
        config = carregar_config()
        self.ordem = config["ordem"]
        self.seletor = config["seletor"]
        self.estilo_console = config["estilo_console"]
        self.fundo_padrao = config["fundo_padrao"]
        self.sons_ativos = config["sons"]
        self.som = GerenciadorSons(ativo=self.sons_ativos)

        self.dialogo_aberto = False
        self.ultima_pasta = ""
        self.dono = None            # instance_id do controle prioritário (1º conectado)
        self.ultimo_erro = ("", 0.0)
        self.encerrando = False
        self.ultima_atividade = 0.0
        self.mostrado_em = 0.0
        ordenar(self.biblioteca, self.ordem)
        self.aba = TODOS
        self.jogos = list(self.biblioteca)
        self.fator_rolagem = 0.0
        self.rolando = None
        self.deslocamento = 0.0
        self.animacao = None
        self.sel = 0
        self.visivel = False

        # Gerenciamento robusto de múltiplos controles (Bluetooth, Dongle & Cabo)
        self.controles = []
        self.controles_por_id = {}   # instance_id -> dict(ctrl, joy, nome)
        self.ordem_conexao = []      # [instance_id_1, instance_id_2, ...] (1º tem prioridade)
        self.estado_controles = None
        self.proxima_checagem_controles = 0.0
        self.proxima_checagem_foco = 0.0
        self.antes = {}
        self.repetir_em = 0

        self.jogo = None
        self.confirmando = False
        self.menu_fps = False
        self.opcao_fps = 0
        self.cache = collections.OrderedDict()
        self.pixels_no_cache = 0
        self.proxima_checagem_frente = 0.0
        self.ultimo_pid_titulo_frente = (0, "")
        self.relogio_preciso = False
        self.painel = None
        self.sumidos = set()
        self.pil_cache = collections.OrderedDict()
        self.pil_fila = collections.deque()
        self.pil_em_andamento = set()
        self.pil_lock = threading.Lock()
        self.pil_evento = threading.Event()
        self._workers_iniciados = False
        self._fundo_rgba_worker = False
        self._sujo = True
        self.alvos = []
        self.nome_alvo = ""
        self.tema = config["tema"]
        self.fps = config["fps"]
        self.escala = config["escala"]
        self.categorias = [str(c) for c in config["categorias"]]
        for j in self.biblioteca:
            if j.get("categoria") and j["categoria"] not in self.categorias:
                self.categorias.append(j["categoria"])
        self.legendas = False
        self.ultimo_na_frente = (None, "")
        self.teve_foco = False
        self.frente_ao_mostrar = 0
        self.janela_anterior = None
        self.ultima_janela = None
        self.fora_desde = None
        self.pedido_abrir = None
        self.toast_texto = ""
        self.toast_ate = 0.0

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

        # Ícone na bandeja do sistema (abrir / encerrar)
        self.bandeja = BandejaSistema(
            ao_abrir=lambda: self.root.after(0, self.mostrar) if not self.encerrando else None,
            ao_sair=lambda: self.root.after(0, self.encerrar) if not self.encerrando else None,
        )

        self.tela = None
        self.posicao_mouse = None
        self.sumir_mouse = None
        if usar_canvas_tk:
            self.tela = tk.Canvas(self.root, bg=TEMAS[self.tema][0], highlightthickness=0)
            self.tela.pack(fill="both", expand=True)
            self.tela.bind("<Configure>", lambda e: self.desenhar())
            self.tela.bind("<Motion>", self.mouse_moveu)
            self.tela.tag_bind("btn_fps", "<Button-1>", lambda e: self.abrir_menu_fps())
            self.tela.tag_bind("fps_60", "<Button-1>", lambda e: self.definir_fps(60))
            self.tela.tag_bind("fps_ilimitado", "<Button-1>", lambda e: self.definir_fps(0))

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

        pygame.display.init()
        pygame.joystick.init()
        controller.init()

    def notificar(self, texto, duracao=2.4):
        self.toast_texto = texto
        self.toast_ate = time.perf_counter() + duracao
        self.desenhar()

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
        self.som.dormir()
        if self.bandeja:
            self.bandeja.remover()
        for info in self.controles_por_id.values():
            try:
                info["ctrl"].quit()
            except Exception:
                pass
        self.controles_por_id.clear()
        self.ordem_conexao.clear()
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
        self.som.tocar("confirmar")
        self.desenhar()

    def definir_fps(self, valor):
        self.fps = 60 if valor == 60 else 0
        self.menu_fps = False
        self.som.tocar("confirmar")
        self.salvar_config()
        self.desenhar()

    # ---------- cache e pré-carregamento paralelo em segundo plano ----------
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
            self.pil_fila.clear()
            self.pil_em_andamento.clear()
        self.fundo_atual = None

    def _garantir_workers(self):
        if not self._workers_iniciados:
            self._workers_iniciados = True
            for _ in range(4):
                threading.Thread(target=self._worker_imagens, daemon=True).start()

    def _enfileirar_pil(self, tarefa, urgente=False):
        self._garantir_workers()
        chave = tarefa[0]
        with self.pil_lock:
            if chave in self.pil_cache or chave in self.pil_em_andamento:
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
                    if chave in self.pil_cache or chave in self.pil_em_andamento or chave in self.cache:
                        continue
                    self.pil_em_andamento.add(chave)

                try:
                    tipo = tarefa[1]
                    if tipo == "capa":
                        _, _, caminho, w, h = tarefa
                        img = preparar_capa_pil(caminho, w, h)
                    elif tipo == "fundo":
                        _, _, caminho, w, h, tema = tarefa
                        img = preparar_fundo_pil(caminho, w, h, tema, rgba=self._fundo_rgba_worker)
                    else:
                        img = None
                finally:
                    with self.pil_lock:
                        self.pil_em_andamento.discard(chave)

                if not self.visivel:
                    continue
                with self.pil_lock:
                    self.pil_cache[chave] = img
                    self.pil_cache.move_to_end(chave)
                    while len(self.pil_cache) > 96:
                        self.pil_cache.popitem(last=False)
                self._sujo = True

    def agendar_precarregamento(self, L, A, w, h, grande, incluir_fundos=True):
        if not self.visivel:
            return
        self._garantir_workers()
        fila = collections.deque()

        if incluir_fundos and self.fundo_padrao:
            caminho_fp = caminho_da_capa(self.fundo_padrao)
            chave_fp = ("fundo", caminho_fp, L, A, self.tema)
            if chave_fp not in self.cache:
                fila.append((chave_fp, "fundo", caminho_fp, L, A, self.tema))

        if self.jogos:
            total = len(self.jogos)
            ordem = [self.sel]
            for dist in range(1, total):
                for idx in ((self.sel + dist) % total, (self.sel - dist) % total):
                    if idx not in ordem:
                        ordem.append(idx)

            for pos, idx in enumerate(ordem):
                jogo = self.jogos[idx]
                if jogo.get("capa"):
                    caminho = caminho_da_capa(jogo["capa"])
                    chave_g = (caminho, grande[0], grande[1])
                    if chave_g not in self.cache:
                        fila.append((chave_g, "capa", caminho, grande[0], grande[1]))
                    if w != grande[0] or h != grande[1]:
                        chave_n = (caminho, w, h)
                        if chave_n not in self.cache:
                            fila.append((chave_n, "capa", caminho, w, h))
                if incluir_fundos and jogo.get("fundo") and pos <= 3:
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
                json.dump({
                    "tema": self.tema,
                    "legendas": self.legendas,
                    "fps": self.fps,
                    "escala": self.escala,
                    "categorias": self.categorias,
                    "ordem": self.ordem,
                    "seletor": self.seletor,
                    "estilo_console": self.estilo_console,
                    "fundo_padrao": self.fundo_padrao,
                    "sons": self.sons_ativos,
                }, f, ensure_ascii=False)
        except OSError:
            pass

    def alternar_sons(self):
        self.sons_ativos = not self.sons_ativos
        self.som.ativo = self.sons_ativos
        self.salvar_config()
        if self.sons_ativos:
            self.som.tocar("confirmar")
            self.notificar("Sons do menu ativados")
        else:
            self.som.dormir()
            self.notificar("Sons do menu desativados")

    def alternar_legendas(self):
        if self.painel or self.menu_fps:
            return
        self.legendas = not self.legendas
        self.som.tocar("aba")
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
        if self.id_legenda and self.tela:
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
        self.som.tocar("aba")
        self.salvar_config()
        self.root.configure(bg=TEMAS[self.tema][0])
        if self.tela:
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
        if not self.tela:
            return
        fator = round(self.fator_rolagem, 4)
        if fator == self.ultimo_fator_desenhado:
            return
        self.ultimo_fator_desenhado = fator
        for idx, item_id, x_novo, dx, y in self.itens_cartas:
            x = x_novo + dx * fator
            self.tela.coords(item_id, x, y)
            self.posicoes_cartas[idx] = x

    def desenhar(self):
        if not self.tela:
            return
        t = self.tela
        L, A = t.winfo_width(), t.winfo_height()
        if A < 100 or not self.visivel:
            return
        _, CARTAO, DESTAQUE, TEXTO, SUAVE = TEMAS[self.tema]

        arte = (self.jogos[self.sel].get("fundo") if self.jogos else None) or self.fundo_padrao or None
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
            y = A * .468
            if (max(x, x_novo) + cw / 2 < -passo
                    or min(x, x_novo) - cw / 2 > L + passo):
                continue
            self.posicoes_cartas[i] = x
            raio = cw // 16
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

        texto(L / 2, A * .815, self.jogos[self.sel]["nome"], .04, negrito=True)
        self.agendar_precarregamento(L, A, w, h, grande)

    def ocultar_mouse(self):
        if self.sumir_mouse:
            self.root.after_cancel(self.sumir_mouse)
            self.sumir_mouse = None
        if self.tela:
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
        if self.tela:
            self.tela.configure(cursor="")
        self.sumir_mouse = self.root.after(3000, self.ocultar_mouse)

    def guardar_janela(self):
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
        self.som.preaquecer()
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

    def _dormir_som_se_oculto(self):
        if not self.visivel:
            self.som.dormir()

    def esconder(self, manter_som=False):
        self.visivel = False
        self.precisao_do_relogio(False)
        if manter_som:
            self.root.after(800, self._dormir_som_se_oculto)
        else:
            self.som.dormir()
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
        """Menu fechado não precisa de imagens: libera tudo e compacta RAM."""
        if not self.encerrando and self.tela:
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
        liberar_memoria_windows()

    # ---------- ações ----------
    def mover(self, passo):
        self.ultima_atividade = time.monotonic()
        if self.painel:
            self.mover_painel(passo, 0)
            return
        if self.menu_fps:
            self.opcao_fps = 1 - self.opcao_fps
            self.som.tocar("mover")
            self.desenhar()
            return
        if self.jogos and not self.confirmando:
            antes = self.sel
            novo_sel = (self.sel + passo) % len(self.jogos)
            if novo_sel == antes:
                return
            self.som.tocar("mover")
            deu_a_volta = novo_sel != antes + passo
            anteriores = dict(self.posicoes_cartas)
            self.sel = novo_sel
            L = self.tela.winfo_width() if self.tela else 0
            A = self.tela.winfo_height() if self.tela else 0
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
                self.som.tocar("confirmar")
                self.painel["itens"][self.painel["sel"]][1]()
            return
        if self.menu_fps:
            self.definir_fps(60 if self.opcao_fps == 0 else 0)
            return
        if self.confirmando:
            self.som.tocar("voltar")
            self.fechar_jogo()
        else:
            self.abrir()

    def voltar(self):
        self.ultima_atividade = time.monotonic()
        self.som.tocar("voltar")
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
            self.som.tocar("aviso")
            self.localizar()
            return
        procs = self.processos_do_jogo()
        if procs:
            if self.jogo and jogo["caminho"] == self.jogo["caminho"]:
                self.som.tocar("abrir_jogo")
                self.esconder(manter_som=True)
                hwnd = janela_dos_processos({p.pid for p in procs})
                if hwnd:
                    restaurar_janela(hwnd)
            else:
                self.som.tocar("aviso")
                self.pedir_fechamento(incluir_janela=False)
            return
        caminho = jogo["caminho"]
        self.som.tocar("abrir_jogo")
        permitir_foco_externo()
        self.esconder(manter_som=True)
        try:
            pygame.event.pump()
            self.root.update_idletasks()
        except Exception:
            pass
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

    def confirmar_encerrar_launcher(self):
        self.som.tocar("aviso")
        self.abrir_painel(
            "Encerrar o launcher?",
            [("Sim, encerrar", self.encerrar), ("Não, voltar", self.fechar_painel)],
            aviso="O programa será fechado completamente",
        )

    def menu_opcoes(self):
        if self.confirmando or self.menu_fps:
            return
        if self.painel:
            self.som.tocar("voltar")
            self.fechar_painel()
            return
        self.som.tocar("confirmar")
        itens = []
        if self.jogos:
            itens = [("Renomear", self.teclado),
                     ("Trocar capa", lambda: self.trocar_imagem("capa")),
                     ("Fundo deste jogo", lambda: self.trocar_imagem("fundo"))]
            if self.jogos[self.sel].get("fundo"):
                itens.append(("Remover fundo deste jogo", self.tirar_fundo))
            itens += [("Localizar arquivo do jogo", self.localizar),
                      ("Remover da lista", self.perguntar_remocao)]
        itens.append(("Adicionar jogo", self.adicionar_pelo_menu))
        itens.append(("Encerrar launcher", self.confirmar_encerrar_launcher))
        itens.append(("Fechar menu", self.fechar_painel))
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
                self.som.tocar("confirmar")
                p["ok"](p["texto"].strip())
            return
        self.som.tocar("mover")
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
        self.som.tocar("mover")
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
        cadastrados = {os.path.normcase(j["caminho"]): j["nome"] for j in self.biblioteca}
        achados = {}
        for p in psutil.process_iter(["exe"]):
            exe = os.path.normcase(p.info["exe"] or "")
            if exe in cadastrados:
                achados[p.pid] = (p, cadastrados[exe])
        return achados

    def completar_alvos(self, alvos):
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
            self.limpar_cache()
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

    # ---------- controle (Bluetooth, Dongle & Cabo com prioridade para P1) ----------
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
                            ("back", pygame.CONTROLLER_BUTTON_BACK),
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

    def atualizar_controles(self, agora, forcar=False):
        if not forcar and agora < self.proxima_checagem_controles:
            return
        self.proxima_checagem_controles = agora + 0.25
        total = pygame.joystick.get_count()
        validos = tuple(i for i in range(total) if controller.is_controller(i))
        estado_atual = (total, validos)
        if not forcar and estado_atual == self.estado_controles:
            return

        self.estado_controles = estado_atual
        tinha_controles = len(self.ordem_conexao)
        dono_anterior = self.ordem_conexao[0] if self.ordem_conexao else None

        ativos_ids = set()
        for i in validos:
            try:
                joy = pygame.joystick.Joystick(i)
                iid = joy.get_instance_id()
                ativos_ids.add(iid)
                if iid not in self.controles_por_id:
                    c = controller.Controller(i)
                    nome = (c.name or joy.get_name() or f"Controle {len(self.ordem_conexao) + 1}").strip()
                    self.controles_por_id[iid] = {"ctrl": c, "joy": joy, "nome": nome}
                    self.ordem_conexao.append(iid)
                    self.antes[iid] = self.ler_botoes(c, apenas_atalho=not self.visivel)
            except Exception:
                pass

        for iid in list(self.ordem_conexao):
            if iid not in ativos_ids:
                info = self.controles_por_id.pop(iid, None)
                self.antes.pop(iid, None)
                self.ordem_conexao.remove(iid)
                if info:
                    try:
                        info["ctrl"].quit()
                    except Exception:
                        pass

        self.controles = [self.controles_por_id[iid]["ctrl"] for iid in self.ordem_conexao]
        self.dono = self.ordem_conexao[0] if self.ordem_conexao else None

        agora_qtd = len(self.ordem_conexao)
        if tinha_controles == 0 and agora_qtd > 0:
            self.mostrar()
        elif agora_qtd == 0 and tinha_controles > 0:
            self.esconder()
        elif agora_qtd != tinha_controles and self.visivel:
            if agora_qtd > tinha_controles:
                self.som.tocar("aba")
                self.notificar(f"Controle P{agora_qtd} conectado · P1 mantém prioridade")
            elif self.dono != dono_anterior and self.dono is not None:
                self.som.tocar("aviso")
                self.notificar("P1 desconectado · Controle 2 assumiu (P1)")
            else:
                self.desenhar()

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
        elif "back" in novos and not self.painel and not self.confirmando:
            self.confirmar_encerrar_launcher()
        elif "x" in novos:
            if self.painel and self.painel["tipo"] == "teclado":
                self.painel["texto"] = self.painel["texto"][:-1]
                self.som.tocar("mover")
                self.desenhar()
            else:
                self.alternar_legendas()
        elif "y" in novos:
            self.trocar_tema()
        elif "l1" in novos:
            self.trocar_aba(-1)
        elif "r1" in novos:
            self.trocar_aba(1)
        elif "l2" in novos and not self.painel and not self.confirmando:
            self.mover(-5)
        elif "r2" in novos and not self.painel and not self.confirmando:
            self.mover(5)

    def processar_eventos(self):
        houve_mudanca_ctrl = False
        for _ in pygame.event.get([pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED]):
            houve_mudanca_ctrl = True
        pygame.event.pump()
        if houve_mudanca_ctrl:
            self.atualizar_controles(time.monotonic(), forcar=True)

    def quadro(self):
        pass

    def esta_animando(self):
        return False

    def _intervalo_ciclo(self, inicio_ciclo):
        if not self.visivel:
            return 350 if not self.ordem_conexao else 65
        if self.esta_animando() or (time.monotonic() - self.ultima_atividade < 0.4):
            return 1
        return 50

    def avisar(self, titulo, mensagem):
        self.som.tocar("aviso")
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
            estado = {}
            novos_de = {}
            for iid in self.ordem_conexao:
                info = self.controles_por_id.get(iid)
                if not info:
                    continue
                b = self.ler_botoes(info["ctrl"], apenas_atalho=apenas_atalho)
                estado[iid] = b
                novos_de[iid] = b - self.antes.get(iid, set())
            self.antes = estado

            if self.visivel:
                self.checar_foco(agora)
                if self.id_relogio:
                    minuto = time.strftime("%H:%M")
                    if minuto != self.ultimo_minuto:
                        self.ultimo_minuto = minuto
                        self.tela.itemconfigure(self.id_relogio, text=minuto)

            if not self.visivel and agora >= self.proxima_checagem_frente:
                self.proxima_checagem_frente = agora + (0.6 if self.jogo else 1.2)
                atual_frente = janela_da_frente()
                if atual_frente != self.ultimo_pid_titulo_frente:
                    self.ultimo_pid_titulo_frente = atual_frente
                    frente = self.processo_da_frente()
                    if frente[0]:
                        self.ultimo_na_frente = frente
                        self.ultima_janela = identificador_da_frente()

            abriu = next((iid for iid in self.ordem_conexao
                          if iid in estado and ("home" in novos_de[iid]
                                                or (COMBO <= estado[iid] and novos_de[iid] & COMBO))), None)
            if abriu is not None:
                if not self.confirmando and not self.tem_grab():
                    self.dono = self.ordem_conexao[0] if self.ordem_conexao else abriu
                    self.pedir_fechamento(incluir_janela=not self.visivel)
            elif (self.visivel and not self.tem_grab()
                  and self.fora_desde is None):
                dono = self.ordem_conexao[0] if self.ordem_conexao else None
                self.dono = dono
                if dono is not None and dono in estado:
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
                if self.visivel:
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
    """Interface acelerada por placa de vídeo (pygame._sdl2) com estética de console."""
    TITULO = "Meus Jogos - Launcher"

    def __init__(self):
        super().__init__(usar_canvas_tk=False)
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
        if self.toast_texto and time.perf_counter() < self.toast_ate:
            return True
        return any(0.002 < z < 0.998 for z in self.zoom.values())

    def _intervalo_ciclo(self, inicio_ciclo):
        if not self.visivel:
            return 350 if not self.ordem_conexao else 65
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
        self.som.preaquecer()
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
        w, h = self.tamanho_capa()
        e = self.escala / 100
        grande = (int(w * 1.18 * e), int(h * 1.18 * e))
        self.agendar_precarregamento(self.L, self.A, grande[0], grande[1], grande)

    def trazer_para_frente(self):
        try:
            self.janela.focus()
            hwnd = _USER32.FindWindowW(None, self.TITULO)
            if hwnd:
                restaurar_janela(hwnd)
        except (AttributeError, OSError, pygame.error):
            pass

    def esconder(self, manter_som=False):
        self.visivel = False
        self.precisao_do_relogio(False)
        if manter_som:
            self.root.after(800, self._dormir_som_se_oculto)
        else:
            self.som.dormir()
        if self._timer_fundo:
            self.root.after_cancel(self._timer_fundo)
            self._timer_fundo = None
        self.confirmando = False
        self.menu_fps = False
        self.painel = None
        self._aguardando_texturas = False
        self.zoom.clear()
        self.fundo_atual = self.fundo_anterior = None
        self.limpar_cache()
        self.texturas.clear()
        self.pixels_texturas = 0
        self.fontes.clear()
        self.tela_gpu = None
        if self.janela is not None:
            self.janela.destroy()
            self.janela = None
        pygame.mouse.set_visible(True)
        with _MASCARAS_LOCK:
            _MASCARAS.clear()
        _LUTS_FUNDO.clear()
        gc.collect()
        liberar_memoria_windows()

    def desenhar(self):
        self.marcar_sujo()

    def limpar_cache(self):
        self.texturas.clear()
        self.pixels_texturas = 0
        with self.pil_lock:
            self.pil_cache.clear()
            self.pil_fila.clear()
            self.pil_em_andamento.clear()
        self.fundo_atual = self.fundo_anterior = None
        self._sujo = True

    def avisar(self, titulo, mensagem):
        self.som.tocar("aviso")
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
        if self.visivel and hasattr(self, "L"):
            w, h = self.tamanho_capa()
            e = self.escala / 100
            grande = (int(w * 1.18 * e), int(h * 1.18 * e))
            self.agendar_precarregamento(self.L, self.A, grande[0], grande[1], grande)

    def trocar_aba(self, passo):
        if self.painel or self.confirmando:
            return
        abas = self.abas()
        self.aba = abas[(abas.index(self.aba) + passo) % len(abas)]
        self.sel = 0
        self.som.tocar("aba")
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
        self.notificar("Adicionado aos favoritos" if jogo["favorito"] else "Removido dos favoritos")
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

    # ---------- Personalização do Menu (Fundo Estático / Ondas / Tema / Sons) ----------
    def menu_personalizacao(self):
        def escolher_fundo_global():
            inicial = os.path.join(os.path.expanduser("~"), "Downloads")

            def aplicar_fundo(caminho):
                try:
                    self.fundo_padrao = guardar_capa(caminho)
                    self.salvar_config()
                except OSError as erro:
                    self.abrir_painel("Não consegui salvar a imagem", [("OK", self.fechar_painel)],
                                      aviso=str(erro))
                    return
                self.limpar_cache()
                self.menu_personalizacao()

            self.escolher_arquivo("Escolha a imagem de fundo padrão", IMAGENS, aplicar_fundo, inicial)

        def restaurar_ondas_padrao():
            self.fundo_padrao = ""
            self.salvar_config()
            self.limpar_cache()
            self.menu_personalizacao()

        rotulo_estilo = ESTILOS_CONSOLE[self.estilo_console]
        rotulo_tema = "Escuro" if self.tema == "escuro" else "Claro"
        rotulo_sons = "Ativados" if self.sons_ativos else "Desativados"

        itens = [
            (f"Estilo das ondas: {rotulo_estilo}", self.escolher_estilo_console),
            ("Escolher imagem de fundo padrão", escolher_fundo_global),
        ]
        if self.fundo_padrao:
            itens.append(("Restaurar ondas padrão", restaurar_ondas_padrao))
        itens += [
            (f"Tema: {rotulo_tema}", lambda: (self.trocar_tema(forcar=True), self.menu_personalizacao())),
            (f"Sons do menu: {rotulo_sons}", lambda: (self.alternar_sons(), self.menu_personalizacao())),
            (f"Tamanho do menu: {self.escala}%", self.escolher_tamanho),
            ("Voltar", self.menu_opcoes),
        ]
        self.abrir_painel("Personalização", itens, voltar=self.menu_opcoes,
                          aviso="Fundo padrão usado nos jogos sem imagem própria")

    def escolher_estilo_console(self):
        def aplicar(codigo):
            self.estilo_console = codigo
            self.fundo_padrao = ""
            self.salvar_config()
            self.limpar_cache()
            self.menu_personalizacao()

        itens = [
            (nome + ("  (atual)" if cod == self.estilo_console and not self.fundo_padrao else ""),
             lambda cod=cod: aplicar(cod))
            for cod, nome in ESTILOS_CONSOLE.items()
        ]
        itens.append(("Voltar", self.menu_personalizacao))
        self.abrir_painel("Estilo das ondas de fundo", itens, voltar=self.menu_personalizacao)

    # ---------- tamanho do menu ----------
    def escolher_tamanho(self):
        def aplicar(valor):
            self.escala = valor
            self.salvar_config()
            self.limpar_cache()
            self.escolher_tamanho()

        itens = [(f"{v}%" + ("  (atual)" if v == self.escala else ""), lambda v=v: aplicar(v))
                 for v in TAMANHOS]
        itens.append(("Voltar", self.menu_personalizacao))
        self.abrir_painel("Tamanho do menu", itens, voltar=self.menu_personalizacao)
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
        grande = (int(w * 1.18 * e), int(h * 1.18 * e))
        self.agendar_precarregamento(self.L, self.A, grande[0], grande[1], grande,
                                     incluir_fundos=True)
        self._sujo = True

    def mover(self, passo):
        self.marcar_sujo()
        if self.painel:
            self.mover_painel(passo, 0)
        elif self.jogos and not self.confirmando:
            novo = (self.sel + passo) % len(self.jogos)
            if novo == self.sel:
                return
            self.som.tocar("mover")
            if abs(passo) > 1 or novo != self.sel + passo:
                self.camera = float(novo)
            self.sel = novo
            if self._timer_fundo:
                self.root.after_cancel(self._timer_fundo)
            self._timer_fundo = self.root.after(90, self._agendar_fundo_pos_rolagem)

    def menu_opcoes(self):
        if self.confirmando or self.menu_fps:
            return
        if self.painel and self.painel.get("titulo") == "Opções":
            self.som.tocar("voltar")
            self.fechar_painel()
            return
        self.som.tocar("confirmar")
        itens = []
        if self.jogos:
            favorito = self.jogos[self.sel].get("favorito")
            itens += [
                ("Tirar dos favoritos" if favorito else "Favoritar", self.alternar_favorito),
                ("Mover para categoria", self.mover_para),
                ("Renomear", self.teclado),
                ("Trocar capa", lambda: self.trocar_imagem("capa")),
                ("Fundo deste jogo", lambda: self.trocar_imagem("fundo")),
            ]
            if self.jogos[self.sel].get("fundo"):
                itens.append(("Remover fundo deste jogo", self.tirar_fundo))
            itens += [
                ("Localizar arquivo do jogo", self.localizar),
                ("Remover da lista", self.perguntar_remocao),
            ]
        itens += [
            ("Personalização (Fundo, Tema, Sons)", self.menu_personalizacao),
            ("Adicionar jogo", self.adicionar_pelo_menu),
            ("Nova categoria", self.nova_categoria),
        ]
        if self.categorias:
            itens.append(("Gerenciar categorias", self.gerenciar_categorias))
        itens += [
            (f"Ordenar: {ORDENS[self.ordem]}", self.escolher_ordem),
            ("Seletor de arquivos: " + ("Windows" if self.seletor == "windows" else "Menu"),
             self.escolher_seletor),
            ("Encerrar launcher", self.confirmar_encerrar_launcher),
            ("Fechar menu", self.fechar_painel),
        ]
        self.abrir_painel("Opções", itens,
                          aviso=self.jogos[self.sel]["nome"] if self.jogos else "")

    def alternar_legendas(self):
        if not self.painel:
            self.legendas = not self.legendas
            self.subida = 1.0
            self.som.tocar("aba")
            self.salvar_config()
            self.marcar_sujo()

    def trocar_tema(self, forcar=False):
        if not self.painel or forcar:
            self.tema = "escuro" if self.tema == "claro" else "claro"
            self.som.tocar("aba")
            self.salvar_config()
            self.limpar_cache()
            self.marcar_sujo()

    # ---------- teclado e mouse ----------
    def processar_eventos(self):
        if not self.visivel:
            houve_ctrl = False
            for _ in pygame.event.get([pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED]):
                houve_ctrl = True
            pygame.event.pump()
            if houve_ctrl:
                self.atualizar_controles(time.monotonic(), forcar=True)
            return
        if self.mouse_ate and time.perf_counter() > self.mouse_ate:
            self.mouse_ate = 0.0
            pygame.mouse.set_visible(False)
        houve_ctrl = False
        for e in pygame.event.get():
            if self.encerrando:
                return
            if e.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                houve_ctrl = True
            elif e.type == pygame.WINDOWCLOSE:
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
        if houve_ctrl:
            self.atualizar_controles(time.monotonic(), forcar=True)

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
        elif k == pygame.K_p:
            self.som.tocar("confirmar")
            self.menu_personalizacao()
        elif k == pygame.K_s:
            self.alternar_sons()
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
                modo = imagem.mode if imagem.mode in ("RGB", "RGBA") else "RGBA"
                if modo != imagem.mode:
                    imagem = imagem.convert(modo)
                imagem = pygame.image.frombytes(imagem.tobytes(), imagem.size, modo)
            t = Texture.from_surface(self.tela_gpu, imagem)
            t.blend_mode = 1
            self.pixels_texturas += t.width * t.height
        self.texturas[chave] = t
        while (self.pixels_texturas > 18_000_000 and len(self.texturas) > 32) or len(self.texturas) > 260:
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
        txt = self.fonte(.025, True).render(nome[:24], True, pygame.Color(cor))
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

        self._aguardando_texturas = True
        self._enfileirar_pil((chave_pil, "capa", caminho, gw, gh), urgente=True)
        return self.textura(("placeholder", jogo["nome"], self.tema),
                            lambda: self._cartao_placeholder(jogo["nome"], gw, gh))

    def fundo_console_padrao_gpu(self):
        """Retorna fundo estático padrão (imagem personalizada global ou ondas do console)."""
        if self.fundo_padrao:
            caminho_fp = caminho_da_capa(self.fundo_padrao)
            if os.path.isfile(caminho_fp):
                chave_tex = ("fundo_global", self.fundo_padrao, self.tema)
                if chave_tex in self.texturas:
                    self.texturas.move_to_end(chave_tex)
                    return self.texturas[chave_tex]
                chave_pil = ("fundo", caminho_fp, self.L, self.A, self.tema)
                with self.pil_lock:
                    tem_pil = chave_pil in self.pil_cache
                    pil_img = self.pil_cache.pop(chave_pil, None)
                if tem_pil and pil_img is not None:
                    return self.textura(chave_tex, lambda: pil_img)
                self._aguardando_texturas = True
                self._enfileirar_pil((chave_pil, "fundo", caminho_fp, self.L, self.A, self.tema), urgente=True)

        chave_est = ("console_estatico", self.tema, self.estilo_console)
        return self.textura(
            chave_est,
            lambda: gerar_fundo_console_estatico(self.tema, self.estilo_console),
        )

    def fundo_gpu(self, jogo):
        arte = jogo.get("fundo") if jogo else None
        if not arte:
            return self.fundo_console_padrao_gpu(), bool(self.fundo_padrao)

        caminho = caminho_da_capa(arte)
        chave_tex = ("fundo", arte, self.tema)
        if chave_tex in self.texturas:
            self.texturas.move_to_end(chave_tex)
            return self.texturas[chave_tex], True

        chave_pil = ("fundo", caminho, self.L, self.A, self.tema)
        with self.pil_lock:
            tem_pil = chave_pil in self.pil_cache
            pil_img = self.pil_cache.pop(chave_pil, None)

        if tem_pil:
            tex = self.textura(chave_tex, lambda: pil_img)
            return (tex, True) if tex else (self.fundo_console_padrao_gpu(), bool(self.fundo_padrao))

        self._aguardando_texturas = True
        self._enfileirar_pil((chave_pil, "fundo", caminho, self.L, self.A, self.tema), urgente=True)
        return self.fundo_console_padrao_gpu(), bool(self.fundo_padrao)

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

    def contorno_caixa(self, rect, cor, espessura, raio, alfa=255):
        r = self.ajustar(rect)
        t = self.textura(("contorno_caixa", r.size, tuple(cor), espessura, raio),
                         lambda: anel(r.w, r.h, tuple(cor)[:3], espessura, raio))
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

    def icone_controle_gpu(self, rect, cor_borda_esq, cor_borda_dir, cor_texto, rotulo="P1", ativo=True):
        """Desenha um ícone moderno de gamepad em contorno suave com P1, P2, ... dentro."""
        r = self.ajustar(rect)
        escuro = self.tema == "escuro"

        def criar():
            aa = 8
            W, H = r.w * aa, r.h * aa
            pt = lambda nx, ny: (nx * W, ny * H)

            # Silhueta ergonômica com recorte superior do touchpad e empunhaduras arredondadas
            contorno = [pt(0.38, 0.25), pt(0.62, 0.25), pt(0.65, 0.16)]
            contorno += _bezier_cubica(pt(0.65, 0.16), pt(0.76, 0.15), pt(0.86, 0.20), pt(0.90, 0.34), 24)
            contorno += _bezier_cubica(pt(0.90, 0.34), pt(0.96, 0.53), pt(0.96, 0.73), pt(0.88, 0.84), 28)
            contorno += _bezier_cubica(pt(0.88, 0.84), pt(0.81, 0.92), pt(0.70, 0.90), pt(0.64, 0.78), 24)
            contorno += _bezier_cubica(pt(0.64, 0.78), pt(0.58, 0.69), pt(0.42, 0.69), pt(0.36, 0.78), 24)
            contorno += _bezier_cubica(pt(0.36, 0.78), pt(0.30, 0.90), pt(0.19, 0.92), pt(0.12, 0.84), 24)
            contorno += _bezier_cubica(pt(0.12, 0.84), pt(0.04, 0.73), pt(0.04, 0.53), pt(0.10, 0.34), 28)
            contorno += _bezier_cubica(pt(0.10, 0.34), pt(0.14, 0.20), pt(0.24, 0.15), pt(0.35, 0.16), 24)
            contorno += [pt(0.35, 0.16), pt(0.38, 0.25)]

            esp = max(5, int(H * 0.088))

            # Máscara do interior translúcido
            masc_interior = Image.new("L", (W, H), 0)
            ImageDraw.Draw(masc_interior).polygon(contorno, fill=255)

            # Máscara do contorno arredondado + linha superior do touchpad
            masc_borda = Image.new("L", (W, H), 0)
            db = ImageDraw.Draw(masc_borda)
            db.line(contorno + [contorno[0]], fill=255, width=esp, joint="curve")
            db.line([pt(0.37, 0.16), pt(0.63, 0.16)], fill=255, width=max(4, int(esp * 0.85)))

            masc_total = ImageChops.lighter(masc_interior, masc_borda)

            # Gradiente horizontal suave na borda (ex.: azul ciano -> índigo como no exemplo)
            c1 = tuple(cor_borda_esq)[:3]
            c2 = tuple(cor_borda_dir)[:3]
            alfa_borda = 252 if ativo else 135
            grad_1d = Image.new("RGBA", (W, 1))
            grad_px = []
            for x in range(W):
                t = x / max(1, W - 1)
                grad_px.append((
                    int(c1[0] + (c2[0] - c1[0]) * t),
                    int(c1[1] + (c2[1] - c1[1]) * t),
                    int(c1[2] + (c2[2] - c1[2]) * t),
                    alfa_borda,
                ))
            grad_1d.putdata(grad_px)
            camada_borda = grad_1d.resize((W, H), Image.NEAREST)
            camada_borda.putalpha(masc_borda.point(lambda v: (v * alfa_borda) // 255))

            fundo_rgba = (13, 17, 25, 210 if ativo else 120) if escuro else (255, 255, 255, 225 if ativo else 135)
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            camada_fundo = Image.new("RGBA", (W, H), fundo_rgba)
            camada_fundo.putalpha(masc_total.point(lambda v: (v * fundo_rgba[3]) // 255))
            img = Image.alpha_composite(img, camada_fundo)
            img = Image.alpha_composite(img, camada_borda)

            sup = pygame.image.frombytes(img.tobytes(), img.size, "RGBA")
            if rotulo:
                tam_fonte = max(14, int(H * 0.34))
                f = pygame.font.SysFont("segoeui", tam_fonte, bold=True)
                c_txt = tuple(cor_texto)[:3] if ativo else (*tuple(cor_texto)[:3], 150)
                txt = f.render(rotulo, True, c_txt)
                sup.blit(txt, txt.get_rect(center=(int(W * 0.50), int(H * 0.47))))
            return pygame.transform.smoothscale(sup, r.size)

        self.textura(
            ("ctrl_icon_v2", r.size, tuple(cor_borda_esq), tuple(cor_borda_dir), tuple(cor_texto), rotulo, ativo, self.tema),
            criar,
        ).draw(dstrect=r)

    def sombra_gpu(self):
        w, h = self.tamanho_capa()
        gw, gh = int(w * 1.18), int(h * 1.18)
        m = int(self.A * .055)

        def criar():
            alfa = Image.new("L", (gw + 2 * m, gh + 2 * m), 0)
            ImageDraw.Draw(alfa).rounded_rectangle((m, m, m + gw, m + gh), gw // 16, fill=145)
            img = Image.new("RGBA", alfa.size, (0, 0, 0, 0))
            img.putalpha(alfa.filter(ImageFilter.GaussianBlur(m / 2.2)))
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

        fundo, arte_personalizada = self.fundo_gpu(self.jogos[self.sel] if self.jogos else None)
        if fundo is not self.fundo_atual:
            self.fundo_anterior, self.fundo_atual, self.mistura = self.fundo_atual, fundo, 0.0
        if self.fundo_anterior and self.mistura < 1:
            self.fundo_anterior.alpha = 255 if fundo else int(255 * (1 - self.mistura))
            self.fundo_anterior.draw(dstrect=(0, 0, L, A))
        if fundo:
            fundo.alpha = int(255 * self.mistura)
            fundo.draw(dstrect=(0, 0, L, A))
            if arte_personalizada:
                apagado = cor

        self.ultimo_minuto_gpu = minuto
        self.desenhar_hud_superior(cartao, destaque, cor, apagado)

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
            self.fileira(dt, suave, cartao, destaque, cor, apagado)

        # Notificação flutuante discreta (Toast)
        if self.toast_texto and agora < self.toast_ate:
            tw = self.fonte(.018, True).size(self.toast_texto)[0] / (self.escala / 100) + A * .045
            th = A * .040
            tx = L / 2 - tw / 2
            ty = A * .125
            self.caixa((tx, ty, tw, th), cartao, int(th * self.escala / 100) // 2, 235)
            self.contorno_caixa((tx, ty, tw, th), destaque, 2, int(th * self.escala / 100) // 2, 170)
            self.escrever(L / 2, ty + th / 2, self.toast_texto, .018, cor, True)
        elif self.toast_texto:
            self.toast_texto = ""

        tela.present()

    def desenhar_hud_superior(self, cartao, destaque, cor, apagado):
        L, A, e = self.L, self.A, self.escala / 100
        y_topo = A * .072

        # Relógio ancorado no canto superior direito
        self.escrever(L * .955, y_topo, self.ultimo_minuto_gpu, .027, cor, True, ancora="midright")

        # Ícones suaves de controle com P1, P2, ... ao lado do relógio
        rel_w = self.fonte(.027, True).size(self.ultimo_minuto_gpu)[0] / e
        ctrl_w = A * .068
        ctrl_h = A * .047
        espaco_ctrl = A * .010
        qtd = len(self.ordem_conexao)

        if qtd == 0:
            ctrl_x = L * .955 - rel_w - A * .020 - ctrl_w
            self.icone_controle_gpu(
                (ctrl_x, y_topo - ctrl_h / 2, ctrl_w, ctrl_h),
                apagado,
                apagado,
                apagado,
                rotulo="",
                ativo=False,
            )
            limite_esq_hud = ctrl_x
        else:
            paleta_jogadores = [
                (pygame.Color("#00b4ff"), pygame.Color("#4f46e5")),  # P1: Azul ciano -> Índigo
                (pygame.Color("#34d399"), pygame.Color("#059669")),  # P2: Verde esmeralda
                (pygame.Color("#fbbf24"), pygame.Color("#ea580c")),  # P3: Âmbar -> Laranja
                (pygame.Color("#f472b6"), pygame.Color("#9333ea")),  # P4: Rosa -> Roxo
            ]
            x_cursor = L * .955 - rel_w - A * .020
            for idx in range(qtd - 1, -1, -1):
                x_cursor -= ctrl_w
                c_esq, c_dir = paleta_jogadores[idx % len(paleta_jogadores)]
                self.icone_controle_gpu(
                    (x_cursor, y_topo - ctrl_h / 2, ctrl_w, ctrl_h),
                    c_esq,
                    c_dir,
                    cor,
                    rotulo=f"P{idx + 1}",
                    ativo=True,
                )
                if idx > 0:
                    x_cursor -= espaco_ctrl
            limite_esq_hud = x_cursor

        if not (self.confirmando or self.painel):
            self.desenhar_abas(cartao, destaque, apagado, limite_direita=limite_esq_hud - A * .022, y_centro=y_topo)

    def desenhar_abas(self, cartao, destaque, apagado, limite_direita=None, y_centro=None):
        L, A, e = self.L, self.A, self.escala / 100
        limite_direita = limite_direita or (L * .82)
        y_centro = y_centro or (A * .072)
        abas = self.abas()
        atual = abas.index(self.aba)
        alt, folga = A * .044, A * .008
        largura = lambda n: self.fonte(.020, n == self.aba).size(n)[0] / e + A * .032
        primeira = 0
        while primeira < atual and sum(largura(n) + folga for n in abas[primeira:atual + 1]) > (limite_direita - L * .045):
            primeira += 1
        x = L * .045
        alfa_inativa = 130 if self.tema == "escuro" else 215
        for nome in abas[primeira:]:
            w = largura(nome)
            if x + w > limite_direita:
                break
            ativa = nome == self.aba
            if ativa:
                self.caixa((x, y_centro - alt / 2, w, alt), destaque, int(alt * e) // 2)
            else:
                self.caixa((x, y_centro - alt / 2, w, alt), cartao, int(alt * e) // 2, alfa_inativa)
            self.escrever(x + w / 2, y_centro, nome, .020,
                          pygame.Color("white") if ativa else apagado, ativa)
            x += w + folga

    def fileira(self, dt, suave, cartao, destaque, cor, apagado):
        L, A = self.L, self.A
        w, h = self.tamanho_capa()
        passo, extra = w + A * .035, w * .09
        base = L * .045 + w * .59 + passo * min(1.0, max(0.0, self.camera))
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
            # Posicionado levemente mais próximo do título do jogo (0.815) do que da barra superior (0.072)
            elevacao_y = A * .468 - A * .008 * z
            r = pygame.Rect(round(x - cw / 2), round(elevacao_y - ch / 2), round(cw), round(ch))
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
                d = int(A * .036)
                marca_fav = pygame.Rect(r.left + 8, r.top + 8, d, d)
                self.caixa(marca_fav, pygame.Color("#14161c"), d // 2, 195)
                self.estrela(marca_fav)
            if jogo["caminho"] in self.sumidos:
                d = int(A * .042)
                selo = pygame.Rect(r.right - d - 8, r.top + 8, d, d)
                self.caixa(selo, pygame.Color("#e0453a"), d // 2)
                self.escrever(*selo.center, "!", .028, pygame.Color("white"), True)

        # Rodapé limpo: apenas nome do jogo e última vez jogado
        jogo = self.jogos[self.sel]
        self.escrever(L / 2, A * .815, jogo["nome"], .044, cor, negrito=True)
        if jogo["caminho"] in self.sumidos:
            self.escrever(L / 2, A * .862, "Arquivo não encontrado  ·  A para localizar", .020,
                          pygame.Color("#e0453a"))
        elif jogo.get("ultimo"):
            self.escrever(L / 2, A * .862, f"Jogado {ha_quanto_tempo(jogo['ultimo'])}",
                          .020, apagado)

        # Barra discreta de posição
        total, largura = len(self.jogos), L * .12
        esp = max(3, int(A * .005))
        parte = max(largura / total, esp * 3)
        x0, y = L / 2 - largura / 2, int(A * .904)
        self.caixa((x0, y, largura, esp), cartao, esp // 2, 180)
        marca = (largura - parte) * min(1.0, max(0.0, self.camera / max(1, total - 1)))
        self.caixa((x0 + marca, y, parte, esp), destaque, esp // 2)

        if self.legendas:
            self.escrever(L / 2, A * .952 + A * .08 * self.subida,
                          "A Jogar   B Voltar   L1/R1 Abas   Start Opções   "
                          "Select Sair   X Legendas   Y Tema   S Som", .017, apagado)

    def painel_gpu(self, cartao, destaque, cor, apagado):
        L, A, p = self.L, self.A, self.painel
        branco = pygame.Color("white")
        alfa_btn = 235 if self.tema == "escuro" else 248

        def botao(x, y, w, h, rotulo, ativo, px):
            self.caixa((x - w // 2, y - h // 2, w, h), destaque if ativo else cartao, h // 4, alfa_btn)
            if ativo:
                self.contorno_caixa((x - w // 2 - 2, y - h // 2 - 2, w + 4, h + 4),
                                    destaque, 2, h // 4 + 2, 160)
            self.escrever(x, y, rotulo, px, branco if ativo else cor, ativo,
                          largura=(w - 12) / L)

        if p["tipo"] == "teclado":
            self.escrever(L / 2, A * .22, p["titulo"], .052, cor, negrito=True)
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
        self.escrever(L / 2, A * .17, p["titulo"][:60], .048, cor, negrito=True)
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
