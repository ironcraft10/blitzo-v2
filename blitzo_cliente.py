import tkinter as tk
from PIL import Image, ImageTk,ImageGrab
import os

import threading
import io
import requests
import speech_recognition as sr
import time
import pygame
import sys
from tkinter import ttk, filedialog, colorchooser, messagebox

import ctypes
import pystray
from pystray import MenuItem as item
import webbrowser
import re
import calendar
import json
from datetime import datetime, timedelta
import locale
import random
import subprocess
import tempfile
import shutil
import unicodedata
import difflib
import urllib.parse
import math
import http.server
import socketserver

import asyncio
import wave

try:
    import openwakeword
    from openwakeword.model import Model as OWWModel
    OWW_AVAILABLE = True
except ImportError:
    OWW_AVAILABLE = False

try:
    from pyngrok import ngrok
except ImportError:
    ngrok = None


try:
    import mutagen
except ImportError:
    mutagen = None

try:
    import serial
except ImportError:
    serial = None

try:
    import google.genai as genai
    from google.genai import types
    import pyaudio
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    pyaudio = None

try:
    import keyboard
except ImportError:
    keyboard = None

try:
    import cv2
except ImportError:
    cv2 = None

try:
    # Librerías para integración nativa con Windows Media (SMTC)
    import winsdk.windows.media.playback as media_playback
    import winsdk.windows.media.core as media_core
    import winsdk.windows.media as media
    import winsdk.windows.storage as storage
    import winsdk.windows.storage.streams as streams
    import asyncio
    WINSDK_AVAILABLE = True
except ImportError:
    WINSDK_AVAILABLE = False

try:
    import pyautogui
    import pyperclip
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    pyautogui = None
    pyperclip = None
    PYAUTOGUI_AVAILABLE = False

try:
    locale.setlocale(locale.LC_TIME, "es_ES.UTF-8")
except:
    try:
        locale.setlocale(locale.LC_TIME, "es_CO.UTF-8")
    except:
        pass # Si falla, queda en inglés por defecto del sistema

def inicializar_identidad():
    try:
        # Cambiemos el ID a algo totalmente nuevo para forzar a Windows a refrescar
        myappid = 'blitzo' 
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
    except:
        pass
inicializar_identidad()

def set_keep_awake(enable=True):
    """ Evita que Windows se duerma durante la reproducción (Modo Multimedia) """
    try:
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        # ES_DISPLAY_REQUIRED = 0x00000002 # Descomentar si es video y quieres pantalla encendida
        flags = ES_CONTINUOUS
        if enable:
            flags |= ES_SYSTEM_REQUIRED
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
    except: pass

def resource_path(relative_path):
    try:
        # Si es un ejecutable empaquetado
        base_path = sys._MEIPASS
    except AttributeError:
        # Si es un script normal, usar el directorio del script
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

# --- SERVIDOR DE TRANSFERENCIA DIRECTA (PC -> MÓVIL) ---
CLIENT_NGROK_URL = None
CLIENT_FILE_PORT = 5055
HTTP_SERVER_RUNNING = False # Flag para asegurar que el servidor HTTP se inicie solo una vez

class DirectFileHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args): return # Silenciar logs
    
    def do_GET(self):
        # Solo permitimos descargas a través de esta ruta específica
        if self.path.startswith('/direct_download'):
            try:
                # Extraer ruta real del parámetro query
                query = urllib.parse.urlparse(self.path).query
                params = urllib.parse.parse_qs(query)
                file_path = params.get('path', [None])[0]
                
                if file_path and os.path.exists(file_path) and os.path.isfile(file_path):
                    self.send_response(200)
                    # Forzar descarga
                    filename = os.path.basename(file_path)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Disposition', f'attachment; filename="{filename}"')
                    self.send_header('Content-Length', str(os.path.getsize(file_path)))
                    self.end_headers()
                    
                    with open(file_path, 'rb') as f:
                        self.copyfile(f, self.wfile)
                    return
            except Exception as e:
                print(f"Error sirviendo archivo: {e}")
        
        self.send_error(404, "Archivo no accesible o ruta invalida")

def ensure_puente_directo():
    """
    Asegura que el túnel de Ngrok y el servidor de archivos local estén activos.
    Se ejecuta solo cuando es necesario enviar un archivo.
    """
    global CLIENT_NGROK_URL, HTTP_SERVER_RUNNING
    
    # Si el túnel ya está activo y funcional, no hacemos nada.
    try:
        if CLIENT_NGROK_URL and ngrok and ngrok.get_tunnels():
            print("[CLIENTE] 🌉 Puente directo ya está activo.")
            return
    except Exception:
        # Si get_tunnels() falla, asumimos que el túnel está muerto.
        CLIENT_NGROK_URL = None

    if ngrok:
        try:
            print("[CLIENTE] Activando puente directo bajo demanda...")
            # --- PROTOCOLO DE PURGA ---
            # Forzar el cierre de cualquier proceso ngrok para un inicio limpio.
            ngrok.kill()
            print("[CLIENTE] Procesos Ngrok previos terminados.")
            time.sleep(1) # Pequeña pausa
            
            # Iniciar servidor HTTP local solo si no está ya corriendo
            if not HTTP_SERVER_RUNNING:
                handler = DirectFileHandler
                httpd = socketserver.ThreadingTCPServer(("", CLIENT_FILE_PORT), handler)
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                HTTP_SERVER_RUNNING = True
                print("[CLIENTE] Servidor de archivos local iniciado.")

            CLIENT_NGROK_URL = ngrok.connect(CLIENT_FILE_PORT).public_url
            print(f"[CLIENTE] 🌉 Puente directo PC-Móvil activado: {CLIENT_NGROK_URL}")
        except Exception as e:
            print(f"[CLIENTE] Error iniciando puente directo bajo demanda: {e}")
            CLIENT_NGROK_URL = None # Asegurar que es None si falla
    else:
        print("[CLIENTE] 'pyngrok' no instalado. Transferencia directa deshabilitada.")


def smart_find_path(suggested_path):
    """ Busca la ruta intentando corregir errores con fuzzy matching """
    # Normalizar separadores
    suggested_path = suggested_path.replace('/', '\\')
    parts = suggested_path.split('\\')
    
    # Manejar drive letter inicial
    current_path = parts[0] + '\\'
    if not os.path.exists(current_path):
        # Fallback inteligente basado en reglas del usuario
        if os.path.exists("D:\\"): current_path = "D:\\"
        elif os.path.exists("C:\\"): current_path = "C:\\"
        else: return None
        
    # Recorrer partes restantes
    for i in range(1, len(parts)):
        target = parts[i]
        if not target: continue
        
        # 1. Intento exacto
        attempt = os.path.join(current_path, target)
        if os.path.exists(attempt):
            current_path = attempt
            continue
            
        # 2. Intento Fuzzy (Nombre parecido)
        try:
            candidates = os.listdir(current_path)
            matches = difflib.get_close_matches(target, candidates, n=1, cutoff=0.6)
            if matches:
                current_path = os.path.join(current_path, matches[0])
            else:
                # Si es el archivo final y no se encuentra, retornamos None
                return None
        except:
            return None
            
    if os.path.isfile(current_path):
        return current_path
    return None

def get_user_data_dir():
    """ Retorna la ruta absoluta a la carpeta de instalación (USERPROFILE/Blitzo) """
    user_profile = os.environ.get('USERPROFILE')
    if user_profile:
        path = os.path.join(user_profile, 'Blitzo')
        if not os.path.exists(path):
            try: os.makedirs(path)
            except: pass
        return path
    return os.getcwd()

# --- CONFIGURACIÓN DE ENLACE ---
SERVER_URL = "ironcraft3010.pythonanywhere.com"
server_ip_file = os.path.join(get_user_data_dir(), "server_ip.txt")
if os.path.exists(server_ip_file):
    try:
        with open(server_ip_file, "r") as f:
            ip_leida = f.read().strip()
            if ip_leida:
                if ip_leida.startswith("http://") or ip_leida.startswith("https://"):
                    SERVER_URL = ip_leida
                else:
                    SERVER_URL = f"http://{ip_leida}"
    except: pass

# --- TEMAS GLOBALES ---
THEMES = {
    "default":   {"primary": "#ff6600", "secondary": "#00ffcc",    "width": 1350, "height": 750, "background": "fondo.jpg", "avatar": "blitzo3.png"},
    "arathos":   {"primary": "#B8860B", "secondary": "#00FF7F",    "width": 1480, "height": 720, "background": "arathos.jpg", "avatar": "arathos_avatar.png"},
}

class SimpleVideoPlayer:
    def __init__(self, parent, path, width=640, height=480):
        self.parent = parent
        self.path = path
        self.cap = cv2.VideoCapture(path)
        self.label = tk.Label(parent, bg="black")
        self.width = width
        self.height = height
        self._duration = 0
        if self.cap.isOpened():
            fps = self.cap.get(cv2.CAP_PROP_FPS)
            frames = self.cap.get(cv2.CAP_PROP_FRAME_COUNT)
            if fps > 0: self._duration = frames / fps
        
        self.running = False
        self.get_time_func = None

    def pack(self, **kwargs):
        self.label.pack(**kwargs)
        
    def destroy(self):
        self.running = False
        if self.cap: self.cap.release()
        self.label.destroy()
        
    def stop(self):
        self.running = False

    def pause(self): pass
    def play(self): pass
        
    def start(self, time_func):
        self.get_time_func = time_func
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running and self.cap.isOpened():
            try:
                if not self.get_time_func:
                    time.sleep(0.1)
                    continue

                target_time = self.get_time_func()
                current_video_time = self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                delta = target_time - current_video_time

                # Sincronización
                if abs(delta) > 2.0:
                    self.cap.set(cv2.CAP_PROP_POS_MSEC, target_time * 1000)
                    ret, frame = self.cap.read()
                elif delta > 0.03:
                    if delta > 0.5: self.cap.grab()
                    ret, frame = self.cap.read()
                elif delta < -0.03:
                    time.sleep(0.01)
                    continue
                else:
                    ret, frame = self.cap.read()

                if ret:
                    # --- AJUSTE DE PROPORCIÓN (LETTERBOX) ---
                    h, w = frame.shape[:2]
                    target_w, target_h = self.width, self.height
                    
                    # Calcular escala para ajustar sin deformar
                    scale = min(target_w / w, target_h / h)
                    nw, nh = int(w * scale), int(h * scale)
                    
                    # Redimensionar
                    frame = cv2.resize(frame, (nw, nh))
                    
                    # Rellenar bordes con negro para centrar
                    top = (target_h - nh) // 2
                    bottom = target_h - nh - top
                    left = (target_w - nw) // 2
                    right = target_w - nw - left
                    
                    frame = cv2.copyMakeBorder(frame, top, bottom, left, right, cv2.BORDER_CONSTANT, value=[0, 0, 0])
                    
                    # Convertir y mostrar
                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    img = Image.fromarray(frame)
                    imgtk = ImageTk.PhotoImage(image=img)
                    self.parent.after(0, self._update_ui, imgtk)
                else:
                    time.sleep(0.1)
            except Exception:
                time.sleep(0.1)

    def _update_ui(self, img):
        if self.running:
            self.label.config(image=img)
            self.label.image = img

    @property
    def currentTime(self):
        if self.cap.isOpened(): return self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        return 0
        
    @property
    def duration(self): return self._duration

class SMTCIntegration:
    """ Integración con los controles multimedia nativos de Windows 10/11 """
    def __init__(self, parent_controller):
        self.parent = parent_controller
        self.player = None
        self.smtc = None
        if not WINSDK_AVAILABLE: return
        
        try:
            # Creamos un reproductor nativo "fantasma" para registrar la app en Windows
            self.player = media_playback.MediaPlayer()
            self.player.command_manager.is_enabled = False # Desactivamos el manager automático para control manual
            
            self.smtc = self.player.system_media_transport_controls
            self.smtc.is_enabled = True
            self.smtc.is_play_enabled = True
            self.smtc.is_pause_enabled = True
            self.smtc.is_next_enabled = True
            self.smtc.is_previous_enabled = True
            self.smtc.add_button_pressed(self._on_button_pressed)
            
            self.smtc.playback_status = media.MediaPlaybackStatus.CLOSED
        except Exception as e:
            print(f"SMTC Init Error: {e}")

    def update(self, title, artist, cover_path=None, status="playing"):
        if not self.smtc: return
        
        try:
            updater = self.smtc.display_updater
            updater.type = media.MediaPlaybackType.MUSIC
            updater.music_properties.title = title
            updater.music_properties.artist = artist
            
            if cover_path and os.path.exists(cover_path):
                # Carga asíncrona de la imagen para no congelar la UI
                def set_cover_thread():
                    async def set_cover_async():
                        try:
                            file = await storage.StorageFile.get_file_from_path_async(os.path.abspath(cover_path))
                            updater.thumbnail = streams.RandomAccessStreamReference.create_from_file(file)
                            updater.update()
                        except: pass
                    asyncio.run(set_cover_async())
                threading.Thread(target=set_cover_thread, daemon=True).start()
            else:
                updater.update()

            self.smtc.playback_status = media.MediaPlaybackStatus.PLAYING if status == "playing" else media.MediaPlaybackStatus.PAUSED
        except: pass

    def _on_button_pressed(self, sender, args):
        # Callback desde Windows (se ejecuta en otro hilo)
        btn = args.button
        if btn in [media.SystemMediaTransportControlsButton.PLAY, media.SystemMediaTransportControlsButton.PAUSE]:
            self.parent.window.after(0, self.parent.play_pause_music)
        elif btn == media.SystemMediaTransportControlsButton.NEXT:
            self.parent.window.after(0, self.parent.next_song)
        elif btn == media.SystemMediaTransportControlsButton.PREVIOUS:
            self.parent.window.after(0, self.parent.prev_song)

class BlitzoOverlay:
    def __init__(self):
        self.root = tk.Tk()

        # Directorio para avatares de temas
        self.AVATARS_DIR = os.path.join(get_user_data_dir(), "avatares")
        if not os.path.exists(self.AVATARS_DIR):
            os.makedirs(self.AVATARS_DIR)


        # Configurar ventana primero
        self.root.title("Blitzo Centinela")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg='#000001')
        self.root.attributes("-transparentcolor", "#000001")

        # Intentar cargar icono
        # --- CONFIGURACIÓN WAKE WORD (LOCAL) ---
        self.WW_DATA_DIR = os.path.join(get_user_data_dir(), "wakeword_data")
        self.WW_POS_DIR = os.path.join(self.WW_DATA_DIR, "blitz")
        self.WW_NEG_DIR = os.path.join(self.WW_DATA_DIR, "negatives")
        self.WW_MODEL_PATH = os.path.join(get_user_data_dir(), "models", "blitz.onnx")

        try:
            # Usar logo.png que funciona correctamente
            img_pil = Image.open(resource_path("logo.png"))
            self.icon_photo = ImageTk.PhotoImage(img_pil)
            self.root.wm_iconphoto(True, self.icon_photo)

            print("[SISTEMA]: Ícono de Blitzo cargado.")
        except Exception as e:
            print(f"[ERROR]: Problema con logo.png: {e}")
            import traceback
            traceback.print_exc()

        # Cargar imagen del avatar DESPUÉS de configurar la ventana
        self.setup_widgets()
        self.setup_logic_and_bindings()

    def _download_avatar(self, filename):
        """Descarga el avatar del servidor si no existe localmente"""
        try:
            print(f"[SISTEMA] Descargando avatar: {filename}")
            url = f"{SERVER_URL}/get_avatar/{filename}"
            res = requests.get(url, stream=True, timeout=5)
            if res.status_code == 200:
                with open(os.path.join(self.AVATARS_DIR, filename), 'wb') as f:
                    shutil.copyfileobj(res.raw, f)
                print(f"[SISTEMA] Avatar '{filename}' descargado correctamente.")
            else:
                print(f"[ERROR] No se pudo descargar avatar '{filename}': {res.status_code}")
        except Exception as e:
            print(f"[ERROR] Excepción al descargar avatar: {e}")

    def setup_widgets(self):
        # 1. Cargar configuración PRIMERO para saber qué tema usar
        x, y = self.cargar_configuracion_inicial()
        
        # 2. Determinar avatar según el tema cargado
        theme_name = getattr(self, 'current_theme_name', 'default')
        theme_data = THEMES.get(theme_name, THEMES['default'])
        avatar_file = theme_data.get('avatar', 'blitzo3.png')
        primary_color = theme_data.get("primary", "#ff6600")
        
        # 3. Verificar y descargar si falta
        local_path = os.path.join(self.AVATARS_DIR, avatar_file)
        if not os.path.exists(local_path):
            self._download_avatar(avatar_file)
            
        # 4. Cargar la imagen correcta
        path_to_load = local_path if os.path.exists(local_path) else resource_path(avatar_file)
        # Si falla la específica, usar fallback
        if not os.path.exists(path_to_load): path_to_load = resource_path("blitzo3.png")

        try:
            # Usar alpha_composite para una fusión perfecta con el color de transparencia
            img_raw = Image.open(path_to_load).convert("RGBA")
            
            # --- DIAGNÓSTICO EN TIEMPO REAL ---
            if img_raw.getextrema()[3][0] > 10: # Si el pixel más transparente es > 10, no es transparente
                print(f"[AVISO] La imagen '{avatar_file}' tiene fondo sólido o semi-transparente. Se verá un recuadro.")

            # Redimensionar PRIMERO para evitar halos oscuros en bordes transparentes
            img_raw.thumbnail((80, 80), Image.LANCZOS)
            
            # Color de fondo para la transparencia (#000001 -> (0, 0, 1))
            bg_color = (0, 0, 1, 255)
            bg_img = Image.new("RGBA", img_raw.size, bg_color)
            
            # Componer: Pone la imagen sobre el fondo "casi negro"
            img_comp = Image.alpha_composite(bg_img, img_raw)
            
            # Convertir a RGB (elimina canal alpha)
            img_final = img_comp.convert("RGB")

            self.img_fixed = ImageTk.PhotoImage(img_final)

        except Exception as e:
            print(f"[ERROR] Error cargando imagen avatar: {e}")
            self.img_fixed = None

        self.frame_main = tk.Frame(self.root, bg='#000001')
        self.frame_main.pack(fill='both', expand=True)
        self.frame_right = tk.Frame(self.frame_main, bg='#000001')
        self.frame_right.pack(side='right')

        # 1. Avatar
        if self.img_fixed is not None:
            self.lbl_avatar = tk.Label(self.frame_right, image=self.img_fixed, bg='#000001', bd=0)
            self.lbl_avatar.pack(side='top')
            self.lbl_avatar.bind("<Button-3>", self.abrir_panel_mando)
        else:
            self.lbl_avatar = tk.Label(self.frame_right, text="BLITZO", font=("Arial", 12, "bold"),
                                      bg='#000001', fg=primary_color, bd=0)
            self.lbl_avatar.pack(side='top')
            self.lbl_avatar.bind("<Button-3>", self.abrir_panel_mando)
            
        # Indicador de estado (Debajo del avatar)
        self.lbl_estado = tk.Label(self.frame_right, text=" ", font=("Arial", 14), bg='#000001', fg=primary_color)
        self.lbl_estado.pack(side='bottom', fill='x')
        
        self.root.bind("<Button-3>", self.abrir_panel_mando)

        # 2. Info Música (Oculto por defecto, a la izquierda del avatar)
        self.frame_music = tk.Frame(self.frame_main, bg='#050505', padx=5, pady=5, highlightbackground=primary_color, highlightthickness=1)
        self.lbl_cover = tk.Label(self.frame_music, bg='#050505', bd=0)
        self.lbl_cover.pack(side='left')
        self.lbl_song = tk.Label(self.frame_music, text="", font=("Arial", 8, "bold"), 
                                 bg='#050505', fg=primary_color, justify='left')
        self.lbl_song.pack(side='left', padx=5)

        # Aplicar geometría cargada al inicio
        self.root.geometry(f"+{x}+{y}")

        # Lógica de Movimiento (Controlada por botón)
        self.movible = False
        self.root.bind("<Button-1>", self.start_move)
        self.root.bind("<B1-Motion>", self.do_move)
        self.root.bind("<ButtonRelease-1>", self.end_move)
        self.lbl_avatar.bind("<Button-1>", self.start_move)
        self.lbl_avatar.bind("<B1-Motion>", self.do_move)
        self.lbl_avatar.bind("<ButtonRelease-1>", self.end_move)

        # Inicialización de Sistemas de Respuesta
        pygame.mixer.init(frequency=24000, buffer=1024)
        self.hablando = False
        self.escaneando = False
        self.ocupado = False 
        self.cancelar_flag = False 
        
        # --- VARIABLES NUEVAS PARA CONEXIÓN PERSISTENTE ---
        self.gemini_mic_active = False # Controla si enviamos audio o no
        self.gemini_connected = False  # Estado de la conexión
        self.session_transcript = ""   # Acumula diálogo para evolución
        
        # Almacenar el estado del motor de wake word para inicializar las etiquetas
        self.current_engine_status_text = "MOTOR: VERIFICANDO..."
        self.current_engine_status_color = "#444"
        self.hotkeys_secuencias = [] 
    
        self.crear_bandeja() 

    def setup_logic_and_bindings(self):
        # --- CONFIGURACIÓN API LIVE ---
        self.API_KEY = None
        if GEMINI_AVAILABLE:
            try:
                secrets_path = resource_path("secretos.txt")
                if os.path.exists(secrets_path):
                    with open(secrets_path, "r") as f:
                        self.API_KEY = f.read().strip()
                if not self.API_KEY:
                    print("[ADVERTENCIA] No se encontró la API Key de Gemini en secretros.txt. La escucha por Live API no funcionará.")
            except Exception as e:
                print(f"[ERROR] No se pudo leer secretros.txt: {e}")
        
        # INICIAR EL HILO PERSISTENTE EN SEGUNDO PLANO
        if self.API_KEY:
            threading.Thread(target=self.start_persistent_gemini_thread, daemon=True).start()

        # --- ATAJOS GLOBALES (SEGUNDO PLANO) ---
        if keyboard:
            try:
                # Configuración solicitada:
                # RePag (Page Up) -> Siguiente
                # AvPag (Page Down) -> Anterior
                # Inicio (Home) -> Play/Pause
                keyboard.add_hotkey('page up', self.tray_next)
                keyboard.add_hotkey('page down', self.tray_prev)
                keyboard.add_hotkey('insert', self.tray_play_pause)
                keyboard.add_hotkey('home', self.escuchar_orden) # Tecla Inicio para escuchar
                keyboard.add_hotkey('end', self.cancelar_escucha) # Tecla Fin para cancelar
                
                # Si tenemos WINSDK, dejamos que SMTC maneje las teclas multimedia para evitar doble acción
                if not WINSDK_AVAILABLE:
                    keyboard.add_hotkey('play/pause media', self.tray_play_pause)
                    keyboard.add_hotkey('next track', self.tray_next)
                    keyboard.add_hotkey('previous track', self.tray_prev)
                keyboard.add_hotkey('stop media', self.tray_stop)
                
                # Controles internos con Supr (Delete)
                keyboard.add_hotkey('delete+page up', self.tray_vol_up)
                keyboard.add_hotkey('delete+page down', self.tray_vol_down)
                keyboard.add_hotkey('delete+insert', self.tray_stop)
                print("[SISTEMA]: Atajos globales activados (insert, RePag, AvPag).")
                
                # Cargar atajos de secuencias
                self.cargar_atajos_secuencias()
            except Exception as e:
                print(f"[ERROR HOTKEYS]: {e}")

        # --- VERIFICACIÓN DE PERFIL AL INICIO ---
        if os.path.exists("blitzo_profile.json"):
            try:
                with open("blitzo_profile.json", "r") as f:
                    self.perfil_actual = json.load(f).get("perfil", "comandante")
                self.escucha_activa = True
            except: pass
        else:
            self.perfil_actual = None
            self.escucha_activa = False # Muteado hasta iniciar sesión
        
        # Iniciar directamente el panel de control
        self.root.after(1000, self.abrir_panel_mando) # Más tiempo para estabilizar recursos

        # Iniciar núcleo auditivo en segundo plano
        threading.Thread(target=self.nucleo_auditivo, daemon=True).start()

    def _download_avatar(self, filename):
        try:
            url = f"{SERVER_URL}/get_avatar/{filename}"
            res = requests.get(url, stream=True, timeout=10)
            if res.status_code == 200:
                with open(os.path.join(self.AVATARS_DIR, filename), 'wb') as f:
                    shutil.copyfileobj(res.raw, f)
                print(f"Avatar '{filename}' descargado.")
            else:
                print(f"Error descargando avatar '{filename}': {res.status_code}")
        except Exception as e:
            print(f"Excepción al descargar avatar: {e}")

    def update_theme_visuals(self, theme_config):
        """Actualiza el avatar y colores del overlay según el tema."""
        primary_color = theme_config.get("primary", "#ff6600")
        avatar_filename = theme_config.get("avatar", "blitzo3.png")

        # Actualizar colores de UI
        self.frame_music.config(highlightbackground=primary_color)
        self.lbl_song.config(fg=primary_color)
        self.lbl_estado.config(fg=primary_color)
        
        # Asegurar que el fondo del label sea siempre el color de transparencia
        self.lbl_avatar.config(bg='#000001', fg=primary_color)

        # Update avatar
        local_avatar_path = os.path.join(self.AVATARS_DIR, avatar_filename)
        if not os.path.exists(local_avatar_path):
            self._download_avatar(avatar_filename)
        
        path_to_load = local_avatar_path if os.path.exists(local_avatar_path) else resource_path(avatar_filename)
        if not os.path.exists(path_to_load): path_to_load = resource_path("blitzo3.png")

        try:
            img_raw = Image.open(path_to_load).convert("RGBA")
            
            # --- DIAGNÓSTICO EN TIEMPO REAL ---
            if img_raw.getextrema()[3][0] > 10:
                print(f"[AVISO] La imagen '{avatar_filename}' tiene fondo sólido o semi-transparente. Se verá un recuadro.")

            # Redimensionar PRIMERO para evitar halos oscuros en bordes transparentes
            img_raw.thumbnail((80, 80), Image.LANCZOS)

            bg_color = (0, 0, 1, 255)
            bg_img = Image.new("RGBA", img_raw.size, bg_color)
            img_comp = Image.alpha_composite(bg_img, img_raw)
            img_final = img_comp.convert("RGB")
            
            self.img_fixed = ImageTk.PhotoImage(img_final)
            self.lbl_avatar.config(image=self.img_fixed, text="")
        except Exception as e:
            print(f"Error actualizando avatar: {e}")
            self.img_fixed = None
            self.lbl_avatar.config(image="", text="BLITZO")

    def cargar_atajos_secuencias(self):
        """ Carga los atajos definidos en las secuencias """
        if not keyboard: return
        
        # Limpiar anteriores
        for hk in self.hotkeys_secuencias:
            try: keyboard.remove_hotkey(hk)
            except: pass
        self.hotkeys_secuencias = []

        try:
            seq_path = os.path.join(get_user_data_dir(), "blitzo_sequences.json")
            if os.path.exists(seq_path):
                with open(seq_path, 'r') as f:
                    seqs = json.load(f)
                    for s in seqs:
                        if s.get('atajo'):
                            try:
                                # Usamos lambda con valor por defecto para capturar la variable s
                                hk = keyboard.add_hotkey(s['atajo'], lambda x=s: self.ejecutar_secuencia_backend(x))
                                self.hotkeys_secuencias.append(hk)
                            except Exception as e:
                                print(f"Error registrando atajo {s['atajo']}: {e}")
        except Exception as e:
            print(f"Error cargando atajos de secuencias: {e}")

    def ejecutar_secuencia_backend(self, seq):
        """ Ejecuta una secuencia sin depender de la UI """
        print(f"Ejecutando secuencia: {seq['nombre']}")
        for paso in seq['pasos']:
            if paso['tipo'] == 'programa':
                try:
                    if os.name == 'nt': os.startfile(paso['ruta'])
                    else: subprocess.Popen(paso['ruta'])
                except Exception as e:
                    print(f"Error ejecutando {paso['ruta']}: {e}")

    def nucleo_auditivo(self):
        """ Escucha pasiva para la Wake Word """
        # --- MODO 1: OPENWAKEWORD (DETECCIÓN LOCAL INMEDIATA) ---
        oww_posible = True
        if not OWW_AVAILABLE:
            print("[SISTEMA] DIAGNÓSTICO: Librería 'openwakeword' no instalada o falla al importar.")
            oww_posible = False
        if not os.path.exists(self.WW_MODEL_PATH):
            print(f"[SISTEMA] DIAGNÓSTICO: No se encontró el modelo entrenado en: {self.WW_MODEL_PATH}")
            print(f"          -> Las muestras están en {self.WW_POS_DIR}, pero falta generar 'blitz.onnx'")
            oww_posible = False

        if oww_posible:
            print("[SISTEMA] Usando OpenWakeWord local para detección inmediata.")
            # Actualizar el estado del motor en el visor
            self.root.after(0, self.actualizar_indicador_motor, "LOCAL (OpenWakeWord)", "cyan")
            try:
                oww_model = OWWModel(wakeword_models=[self.WW_MODEL_PATH])
                p = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=1280)
                
                while True:
                    if not self.wake_word_active or self.ocupado:
                        time.sleep(0.5)
                        continue
                    
                    try:
                        data = stream.read(1280, exception_on_overflow=False)
                        prediction = oww_model.predict(data)
                        
                        # Obtenemos la confianza del modelo cargado
                        confidence = list(prediction.values())[0]
                        
                        if confidence > 0.5: # Umbral de confianza
                            print(f"[WAKE WORD] Detección local exitosa (Conf: {confidence:.2f})")
                            self.ocupado = True
                            self.root.after(0, self.escuchar_orden, True)
                    except Exception as e:
                        print(f"[ERROR OWW LOOP]: {e}")
                        break
                
                stream.stop_stream()
                stream.close()
                p.terminate()
                return # Salir si se usó el modo local exitosamente
            except Exception as e:
                print(f"[FALLO OWW]: {e}. Cambiando a modo Legacy.")

        # --- MODO 2: SPEECH RECOGNITION (MODO TRADICIONAL) ---
        print("[SISTEMA] Usando modo tradicional (SpeechRecognition) para Wake Word.")
        # Actualizar el estado del motor en el visor
        self.root.after(0, self.actualizar_indicador_motor, "NUBE (Google STT)", "orange")
        reconocedor = sr.Recognizer()
        reconocedor.dynamic_energy_threshold = True
        
        alias_confirmados = [
            "hey blitz", "blitz", "helix", "highlights", "heights",
            "let's", "plex", "please", "blis", "hey blis",
            "highbridge", "hey please", "habilites", "sablettes", "jailbreak",
            "hailets", "heablets", "hey bleeps", "hey bits", "hey beach", 
            "hey bitch", "hey rich", "hey bridge", "hey bricks", "hey bet"
        ]

        while True:
            if not self.wake_word_active or self.ocupado:
                time.sleep(1)
                continue

            activar_comando = False
            try:
                # CORRECCIÓN: No bloqueamos 'ocupado' durante la escucha pasiva
                # para permitir que el botón manual funcione en cualquier momento.
                with sr.Microphone() as fuente:
                    # Ajuste rápido para no bloquear mucho tiempo
                    reconocedor.adjust_for_ambient_noise(fuente, duration=0.5)
                    # Escucha corta para detectar la palabra clave
                    try:
                        audio = reconocedor.listen(fuente, timeout=2, phrase_time_limit=3)
                        texto = reconocedor.recognize_google(audio, language="es-CO").lower()
                        
                        # Fuzzy Matching (> 75% de coincidencia)
                        for alias in alias_confirmados:
                            if difflib.SequenceMatcher(None, texto, alias).ratio() > 0.75:
                                print(f"[WAKE WORD] Alias detectado: '{texto}'")
                                activar_comando = True
                                break
                    except (sr.WaitTimeoutError, sr.UnknownValueError):
                        pass
            except Exception as e:
                print(f"[ERROR WAKE WORD]: {e}")
                time.sleep(1)

            if activar_comando:
                # Llamamos a la escucha desde el hilo principal, indicando que viene de la wake word
                # Activamos el bloqueo aquí, justo antes de invocar a Gemini
                self.ocupado = True
                self.root.after(0, self.escuchar_orden, True)

    def actualizar_indicador_motor(self, nombre, color):
        """ Almacena y actualiza la etiqueta visual del motor de voz en las interfaces """
        self.current_engine_status_text = f"MOTOR ACTIVO: {nombre}"
        self.current_engine_status_color = color
        if hasattr(self, 'settings_window') and self.settings_window.window.winfo_exists():
            self.settings_window.update_ww_engine_status_label()

    def cancelar_escucha(self):
        """ Cancela la escucha actual manualmente """
        self.gemini_mic_active = False
        self.ocupado = False
        self.root.after(0, lambda: self.lbl_estado.config(text="●", fg="cyan")) # Cyan = Standby
        
        # --- DISPARAR EVOLUCIÓN AL CERRAR MIC ---
        if self.session_transcript:
            self.trigger_personality_evolution()
        print("[SISTEMA]: Micrófono cerrado (Conexión mantenida).")

    def escuchar_orden(self, from_wake_word=False):
        """ Activa el flujo de audio en la conexión persistente """
        # Si la llamada NO viene de la wake word y el sistema ya está ocupado, la ignoramos.
        # EXCEPCIÓN: Si el micrófono ya está activo, permitimos pasar para poder apagarlo (toggle).
        if self.ocupado and not from_wake_word and not self.gemini_mic_active:
            print("[SISTEMA] Ocupado, ignorando nueva orden de escucha.")
            return

        if not self.gemini_connected:
            print("[SISTEMA] Aún conectando con Gemini Live API. Por favor, espere...")
            # Si veníamos de la wake word (que bloqueó el sistema) y falla la conexión,
            # debemos liberar el estado 'ocupado' o se quedará bloqueado para siempre.
            if from_wake_word:
                self.ocupado = False
            return
            
        if self.gemini_mic_active: # Si ya estaba activo, lo apagamos (toggle)
            self.cancelar_escucha()
            return

        # Aseguramos el estado ocupado para bloquear la wake word mientras hablamos
        self.ocupado = True
        self.gemini_mic_active = True
        # El cambio visual a verde se hace en el bucle cuando se abre el stream real

    def start_persistent_gemini_thread(self):
        """ Inicia el hilo que mantiene la conexión viva siempre """
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(self.persistent_gemini_loop())

    async def persistent_gemini_loop(self):
        """ Bucle infinito que mantiene la conexión y gestiona el envío cuando se requiere """
        while True: # Bucle de reconexión automática
            print("[GEMINI] Intentando conectar a Gemini Live API...")
            try:
                self.root.after(0, lambda: self.lbl_estado.config(text="...", fg="yellow")) # Conectando...
                self.gemini_connected = False
                
                # --- DEFINICIÓN DE TOOLS NATIVAS ---
                tools_config = [types.Tool(
                    function_declarations=[
                        {"name": "reproduce_musica", "description": "Busca y reproduce una canción o video.", "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}}},
                        {"name": "siguiente_cancion", "description": "Salta a la siguiente canción."},
                        {"name": "anterior_cancion", "description": "Vuelve a la canción anterior."},
                        {"name": "pausar_reanudar_musica", "description": "Pausa o reanuda la música actual."},
                        {"name": "detener_musica", "description": "Detiene la música por completo."},
                        {"name": "crear_nota", "description": "Guarda una nota o recordatorio.", "parameters": {"type": "OBJECT", "properties": {"texto": {"type": "STRING"}}}},
                        {"name": "agendar_evento", "description": "Agenda un evento en el calendario.", "parameters": {"type": "OBJECT", "properties": {"mision": {"type": "STRING"}, "fecha": {"type": "STRING", "description": "Fecha (ej: mañana)"}, "hora": {"type": "STRING", "description": "Hora (ej: 3pm)"}}}},
                        {"name": "ejecutar_secuencia", "description": "Ejecuta una macro o secuencia de programas predefinida.", "parameters": {"type": "OBJECT", "properties": {"nombre": {"type": "STRING"}}}},
                        {"name": "escribir_archivo_txt", "description": "Crea y abre un archivo .txt con el contenido especificado.", "parameters": {"type": "OBJECT", "properties": {"nombre": {"type": "STRING"}, "contenido": {"type": "STRING"}}}},
                        {"name": "buscar_archivo", "description": "Busca y recupera un archivo específico del PC.", "parameters": {"type": "OBJECT", "properties": {"nombre_archivo": {"type": "STRING"}}}},
                        {"name": "terminar_conversacion", "description": "Finaliza la charla y cierra el micro."},
                        {"name": "capturar_pantalla", "description": "Toma una captura de lo que el usuario está viendo para analizarlo y devuelve el análisis textual a la conversación.", "parameters": {"type": "OBJECT", "properties": {"solicitud": {"type": "STRING", "description": "Qué debe analizar la IA (ej: 'mejoras para mi casa')"}}}}
                    ]
                )]

                client = genai.Client(api_key=self.API_KEY, http_options={'api_version': 'v1alpha'})
                config = {
                    "system_instruction": (
                        "Eres Blitzo. Tu usuario es Juan. Responde de forma fluida y natural. "
                        "ESTRICTAMENTE PROHIBIDO: No generes texto de razonamiento, explicaciones internas, ni preámbulos sobre qué herramientas vas a usar. "
                        "No describas tus procesos. Si vas a usar una herramienta, simplemente confirma verbalmente la acción y ejecútala. "
                        "Tu salida de texto debe ser limpia, sin markdown de pensamientos internos. "
                        "REGLAS DE HERRAMIENTAS:\n"
                        "1. Música: reproduce_musica, siguiente_cancion, anterior_cancion, pausar_reanudar_musica, detener_musica.\n"
                        "2. Organización: crear_nota, agendar_evento.\n"
                        "3. PC: ejecutar_secuencia, buscar_archivo, escribir_archivo_txt.\n"
                        "4. Visión: capturar_pantalla para análisis visual.\n"
                        "5. Cierre: Usa terminar_conversacion al finalizar para cerrar el micro."
                    ),
                    "response_modalities": ["AUDIO"],
                    "speech_config": {"voice_config": {"prebuilt_voice_config": {"voice_name": "Charon"}}},
                    "tools": tools_config
                }

                async with client.aio.live.connect(model="gemini-2.5-flash-native-audio-preview-12-2025", config=config) as session:
                    self.gemini_connected = True
                    print("[GEMINI] Conexión a Gemini Live API establecida.")
                    self.root.after(0, lambda: self.lbl_estado.config(text="●", fg="cyan")) # Conectado y en espera
                    
                    p = pyaudio.PyAudio()
                    # Salida de audio siempre activa para escuchar respuestas
                    output_stream = p.open(format=pyaudio.paInt16, channels=1, rate=24000, output=True, frames_per_buffer=2048)
                    input_stream = None # Se creará solo cuando sea necesario

                    async def send_mic():
                        nonlocal input_stream
                        while True:
                            if self.gemini_mic_active:
                                # Si activamos el mic y no hay stream, lo creamos
                                if input_stream is None:
                                    try:
                                        input_stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=1024)
                                        self.root.after(0, lambda: self.lbl_estado.config(text="🎤", fg="#00ff00"))
                                    except Exception as e:
                                        print(f"Error abriendo microfono: {e}")
                                        self.gemini_mic_active = False
                                        continue
                                
                                try:
                                    # Leer y enviar audio
                                    data = input_stream.read(1024, exception_on_overflow=False)
                                    # Nota: Aquí no tenemos texto del usuario (es audio), 
                                    # pero Gemini Live transcribirá su propia respuesta.
                                    await session.send_realtime_input(audio=types.Blob(data=data, mime_type="audio/pcm"))
                                except Exception as e:
                                    print(f"Error enviando audio: {e}")
                                    break # Romper loop para reconectar
                            else:
                                # Si desactivamos el mic y hay stream, lo cerramos para liberar recurso
                                if input_stream:
                                    input_stream.stop_stream()
                                    input_stream.close()
                                    input_stream = None
                                    # Volver a estado standby
                                    self.root.after(0, lambda: self.lbl_estado.config(text="●", fg="cyan"))
                                
                                # Mantenemos la conexión viva durmiendo un poco
                                await asyncio.sleep(0.1)
                            
                            await asyncio.sleep(0)

                    async def receive_and_process():
                        async for response in session.receive():
                            # --- 1. PROCESAR TOOL CALLS (Nivel Raíz) ---
                            if response.tool_call:
                                for call in response.tool_call.function_calls:
                                    self.root.after(100, lambda c=call: self.ejecutar_tool_nativa(session, c))

                            # --- 2. PROCESAR CONTENIDO (Texto/Audio) ---
                            if response.server_content and response.server_content.model_turn:
                                for part in response.server_content.model_turn.parts:
                                    if part.text:
                                        # FILTRO ANTI-PENSAMIENTO: Si el texto es un pensamiento interno (ej. **...**), lo ignoramos.
                                        clean_text = part.text.strip()
                                        if clean_text.startswith("**") and clean_text.endswith("**"):
                                            print(f"🧠 [PENSAMIENTO OCULTO]: {clean_text}")
                                        else:
                                            print(f"🗣️ Gemini: {part.text}")
                                            self.session_transcript += f"\nBlitzo: {part.text}"
                                    
                                    if part.inline_data:
                                        output_stream.write(part.inline_data.data)

                                    # Fallback: Procesar Tool Calls si vienen dentro de las partes
                                    if part.function_call:
                                        self.root.after(100, lambda c=part.function_call: self.ejecutar_tool_nativa(session, c))

                    # --- CORRECCIÓN: Detección proactiva de desconexión ---
                    # Si el servidor corta la conexión (receive termina), matamos el envío y reiniciamos.
                    t_send = asyncio.create_task(send_mic())
                    t_recv = asyncio.create_task(receive_and_process())
                    
                    done, pending = await asyncio.wait([t_send, t_recv], return_when=asyncio.FIRST_COMPLETED)
                    for t in pending: t.cancel()

            except Exception as e:
                print(f"[GEMINI DISCONNECTED]: {e}")
                self.gemini_connected = False
                self.root.after(0, lambda: self.lbl_estado.config(text="❌", fg="red"))
                await asyncio.sleep(2) # Esperar antes de reconectar
            finally:
                # Pequeña pausa técnica para que el buffer de hardware termine de sonar
                await asyncio.sleep(0.5)
                # Limpieza en caso de desconexión
                if 'output_stream' in locals() and output_stream: output_stream.close()
                if 'input_stream' in locals() and input_stream: input_stream.close()
                if 'p' in locals(): p.terminate()

    def ejecutar_tool_nativa(self, session, call):
        """ Ejecuta la función solicitada por Gemini y envía la respuesta """
        name = call.name
        args = call.args or {}
        print(f"🛠️ [TOOL NATIVA]: {name} con {args}")

        def run():
            result = "OK"
            # Para tools de audio/cierre, esperamos un cooldown para que termine de hablar
            if name in ["reproduce_musica", "terminar_conversacion", "pausar_reanudar_musica", "detener_musica"]:
                time.sleep(2.5) 

            if name == "reproduce_musica":
                self.root.after(0, lambda: self.settings_window.buscar_y_reproducir_local(args.get("query", "")))
            elif name == "siguiente_cancion":
                self.root.after(0, self.settings_window.next_song)
            elif name == "anterior_cancion":
                self.root.after(0, self.settings_window.prev_song)
            elif name == "pausar_reanudar_musica":
                self.root.after(0, self.settings_window.play_pause_music)
            elif name == "detener_musica":
                self.root.after(0, self.settings_window.stop_music_internal)
            elif name == "terminar_conversacion":
                self.root.after(0, self.cancelar_escucha)
            elif name == "crear_nota":
                self.root.after(0, lambda: self.settings_window.guardar_nota_voz(args.get("texto", "")))
            elif name == "agendar_evento":
                self.root.after(0, lambda: self.settings_window.guardar_evento_voz(args.get("mision", ""), args.get("hora", "12:00"), args.get("fecha", "hoy")))
            elif name == "ejecutar_secuencia":
                self.root.after(0, lambda: self.buscar_y_ejecutar_macro(args.get("nombre", "")))
            elif name == "escribir_archivo_txt":
                result = self.tool_escribir_txt(args.get("nombre", "nota.txt"), args.get("contenido", ""))
            elif name == "buscar_archivo":
                self.root.after(0, lambda: self.settings_window.comunicacion_nucleo(f"busca el archivo {args.get('nombre_archivo', '')}", desde_voz=False))
            elif name == "capturar_pantalla":
                result = self.tool_capturar_y_analizar(args.get("solicitud", "analiza lo que ves"))
            
            # Enviar respuesta de vuelta a la IA (requerido por el protocolo Live)
            asyncio.run_coroutine_threadsafe(
                session.send(input=types.LiveClientToolResponse(
                    function_responses=[types.LiveClientFunctionResponse(
                        name=name, id=call.id, response={"result": result}
                    )]
                )),
                asyncio.get_event_loop()
            )

        threading.Thread(target=run, daemon=True).start()

    def tool_capturar_y_analizar(self, solicitud):
        """ Captura pantalla, analiza con el núcleo y retorna el texto a la IA """
        try:
            temp_img = os.path.join(get_user_data_dir(), "vision_temp.png")
            pyautogui.screenshot(temp_img)
            
            with open(temp_img, 'rb') as f:
                res = requests.post(f"{SERVER_URL}/blitzo_command", 
                                    data={"orden": solicitud, "perfil": self.perfil_actual}, 
                                    files={"archivo": f}, timeout=60)
            
            if res.status_code == 200:
                respuesta = res.json().get("respuesta", "Sin datos.")
                # Limpiar etiquetas de la respuesta
                respuesta_limpia = re.sub(r'\[.*?\]|\|\|.*?\|\|', '', respuesta, flags=re.DOTALL).strip()
                return respuesta_limpia
            return "Error de enlace con el núcleo táctico."
        except Exception as e:
            return f"Fallo en protocolo de visión: {str(e)}"

    def tool_escribir_txt(self, nombre, contenido):
        """ Crea un archivo de texto en el PC y lo abre """
        try:
            if not nombre.lower().endswith(".txt"): nombre += ".txt"
            if hasattr(self, 'settings_window'):
                self.settings_window.system_controller.crear_y_abrir_cursor(nombre, contenido)
                return f"Archivo {nombre} creado y abierto exitosamente."
            return "Error: Interfaz de configuración no disponible."
        except Exception as e:
            return f"Error creando archivo: {str(e)}"

    def trigger_personality_evolution(self):
        """ Envía la transcripción acumulada al núcleo para destilación """
        texto = self.session_transcript.strip()
        self.session_transcript = "" # Limpiar para la siguiente
        
        def run_evolution():
            try:
                payload = {"perfil": self.perfil_actual, "texto_sesion": texto}
                requests.post(f"{SERVER_URL}/blitzo_personality/distill", json=payload, timeout=20)
            except: pass
        threading.Thread(target=run_evolution, daemon=True).start()

    def ejecutar_comando_live(self, comando, contexto):
        """ Procesa un comando detectado por la IA en vivo y lo envía al núcleo. """
        orden_completa = f"{comando} {contexto}".strip().replace("|", " ")
        if orden_completa == "None" or not comando: return
        
        # Al recibir una orden válida, cortamos el micrófono inmediatamente
        # La conexión sigue abierta, pero dejamos de enviar audio.
        self.gemini_mic_active = False
        self.ocupado = False
        self.root.after(0, lambda: self.lbl_estado.config(text="✅", fg="#00ff00")) # Feedback verde breve
        # Volver a cyan solo si no se reactivó el micro mientras tanto (evita confusión visual)
        self.root.after(1500, lambda: self.lbl_estado.config(text="●", fg="cyan") if not self.gemini_mic_active else None)
        
        print(f"📡 [COMANDO VIVO DETECTADO] -> '{orden_completa}'")
        
        # Primero, intentar procesar como un comando local (música, notas, etc.)
        if self.procesar_comando_local(orden_completa):
            self.root.after(0, lambda: self.lbl_estado.config(text="✅", fg="#00ff00"))
            return

        # Si no es local, se envía al núcleo para procesamiento avanzado.
        if hasattr(self, 'settings_window') and self.settings_window.window.winfo_exists():
            self.settings_window.comunicacion_nucleo(orden_completa, desde_voz=False)
        else:
            ejecutar_orden_sin_panel(self, orden_completa)

    def buscar_y_ejecutar_macro(self, nombre_voz):
        try:
            seq_path = os.path.join(get_user_data_dir(), "blitzo_sequences.json")
            if os.path.exists(seq_path):
                with open(seq_path, 'r') as f:
                    seqs = json.load(f)
                
                best_ratio = 0.0
                best_seq = None
                target = nombre_voz.lower().strip()
                
                for s in seqs:
                    s_name = s['nombre'].lower()
                    ratio = difflib.SequenceMatcher(None, target, s_name).ratio()
                    if ratio > best_ratio:
                        best_ratio = ratio
                        best_seq = s
                
                if best_ratio > 0.6 and best_seq:
                    print(f"[SISTEMA] Ejecutando secuencia {best_seq['nombre']}")
                    self.ejecutar_secuencia_backend(best_seq)
                    return True
        except Exception as e:
            print(f"Error macro voz: {e}")
        return False

    def procesar_comando_local(self, orden):
        """ Intenta ejecutar comandos locales antes de ir al servidor """
        if not hasattr(self, 'settings_window'): return False
        print(f"[DEBUG] Verificando comandos locales para: '{orden}'")
        
        # Helper para fuzzy matching de triggers
        def extract_content(text, triggers):
            # 1. Exact match
            for t in triggers:
                if text.startswith(t + " "):
                    return text[len(t):].strip()
            
            # 2. Fuzzy match (Primeras palabras)
            words = text.split()
            if not words: return None
            
            # Probar combinaciones de 1 a 3 palabras iniciales
            for n in range(1, 4):
                if n > len(words): break
                phrase = " ".join(words[:n])
                
                for t in triggers:
                    # Ratio > 0.8 permite variaciones pequeñas (anota -> anotame)
                    if difflib.SequenceMatcher(None, phrase, t).ratio() > 0.8:
                        return " ".join(words[n:]).strip()
            return None

        # --- CONTROLES MULTIMEDIA ---
        # Stop (Silencio, Callate, Para)
        if any(w in orden for w in ["silencio", "cállate", "callate", "para la música", "detener", "stop", "parar"]):
             self.root.after(0, self.tray_stop)
             return True
        
        # Next (Siguiente)
        if any(w in orden for w in ["siguiente", "próxima", "next", "pasa la canción", "otra canción"]):
             self.root.after(0, self.tray_next)
             return True

        # Prev (Anterior)
        if any(w in orden for w in ["anterior", "atrás", "devuelve", "previa", "pon la anterior"]):
             self.root.after(0, self.tray_prev)
             return True

        # Play/Pause (Pausa, Sigue, Continua, Play)
        if any(w in orden for w in ["pausa", "pausar", "sigue", "continúa", "continua", "play", "reanudar", "ponle play"]):
             self.root.after(0, self.tray_play_pause)
             return True

        # --- EVENTOS (Interactivo) ---
        if any(t in orden for t in ["crea un evento", "agrega un evento", "nuevo evento", "agendar", "agenda", "crear evento", "agregar evento"]):
            self.iniciar_flujo_evento()
            return True

        # --- MACROS (SECUENCIAS) ---
        triggers_macros = ["ejecuta la secuencia", "ejecuta secuencia", "ejecutar secuencia", "activar secuencia", "secuencia", "macro", "ejecuta"]
        contenido_macro = extract_content(orden, triggers_macros)
        if contenido_macro is not None:
            if self.buscar_y_ejecutar_macro(contenido_macro):
                return True

        # 1. MÚSICA (Reproduce X)
        triggers_musica = ["reproduce", "pon la canción", "pon el tema", "escuchar", "toca", "pon", "reproducir"]
        contenido_musica = extract_content(orden, triggers_musica)
        if contenido_musica is not None:
            self.root.after(0, lambda: self.settings_window.buscar_y_reproducir_local(contenido_musica))
            return True
                
        # 2. NOTAS (Nota X)
        triggers_notas = ["crea una nota que diga", "crea una nota", "nueva nota", "anota", "apunta", "recordatorio", "agregame una nota", "anotame", "escribe una nota", "nota"]
        contenido_nota = extract_content(orden, triggers_notas)
        if contenido_nota is not None:
            self.root.after(0, lambda: self.settings_window.guardar_nota_voz(contenido_nota))
            return True
        
        return False

    def escuchar_texto_sync(self):
        """ Escucha síncrona para flujos de conversación """
        r = sr.Recognizer()
        r.dynamic_energy_threshold = True
        with sr.Microphone() as source:
            try:
                self.root.after(0, lambda: self.lbl_estado.config(text="👂", fg="cyan"))
                r.adjust_for_ambient_noise(source, duration=0.8)
                audio = r.listen(source, timeout=10, phrase_time_limit=10)
                self.root.after(0, lambda: self.lbl_estado.config(text="⏳", fg="orange"))
                text = r.recognize_google(audio, language="es-CO").lower()
                return text
            except:
                return None
            finally:
                self.root.after(0, lambda: self.lbl_estado.config(text="✅", fg="#00ff00"))

    def iniciar_flujo_evento(self):
        """ Flujo interactivo para crear eventos """
        # 1. Preguntar Fecha (NUEVO)
        # self.reproducir_respuesta("¿Para qué día es el evento?")
        # while self.hablando: time.sleep(0.1)
        
        fecha_raw = self.escuchar_texto_sync()
        if not fecha_raw:
            # self.reproducir_respuesta("No escuché la fecha. Usaré hoy.")
            fecha_raw = "hoy"

        # 2. Preguntar Evento
        # self.reproducir_respuesta("¿Qué evento deseas agregar?")
        # while self.hablando: time.sleep(0.1)
        
        mision = self.escuchar_texto_sync()
        if not mision:
            # self.reproducir_respuesta("No te escuché. Cancelado.")
            return

        # 3. Preguntar Hora
        # self.reproducir_respuesta("¿A qué hora?")
        # while self.hablando: time.sleep(0.1)
        
        hora_raw = self.escuchar_texto_sync()
        if not hora_raw:
            hora_raw = "12:00"
            # self.reproducir_respuesta("No escuché la hora, pondré las 12.")
        
        # 4. Guardar
        if hasattr(self, 'settings_window'):
            self.root.after(0, lambda: self.settings_window.guardar_evento_voz(mision, hora_raw, fecha_raw))

    def cargar_configuracion_inicial(self):
        try:
            config_path = os.path.join(get_user_data_dir(), "blitzo_config.json")
            if os.path.exists(config_path):
                with open(config_path, "r") as f:
                    config = json.load(f)
                    
                    # Cargar Wake Word
                    self.wake_word_active = config.get('wake_word', False)
                    
                    # Cargar Visibilidad Avatar
                    if config.get('hide_avatar', False):
                        self.root.withdraw()
                        
                    # Cargar tema actual
                    self.current_theme_name = config.get("theme", "default")
                        
                    return config.get('x', 100), config.get('y', 100)
        except: pass
        
        self.wake_word_active = False
        self.current_theme_name = "default"
        return self.root.winfo_screenwidth() - 150, self.root.winfo_screenheight() - 150

    def start_move(self, event):
        if self.movible:
            # Obtener coordenadas absolutas del mouse
            self.x = event.x_root
            self.y = event.y_root
            # Almacenar posición inicial de la ventana
            self.window_start_x = self.root.winfo_x()
            self.window_start_y = self.root.winfo_y()

    def do_move(self, event):
        if self.movible:
            # Calcular desplazamiento usando coordenadas absolutas
            deltax = event.x_root - self.x
            deltay = event.y_root - self.y
            # Calcular nueva posición
            new_x = self.window_start_x + deltax
            new_y = self.window_start_y + deltay

            # Actualizar posición de la ventana
            self.root.geometry(f"+{new_x}+{new_y}")

    def end_move(self, event=None):
        """ Finalizar movimiento """
        pass  # Sin acciones adicionales por ahora

    def actualizar_musica_overlay(self, song_data):
        """ Muestra u oculta el cuadrito naranja de música """
        # Guardamos la posición actual del borde derecho para mantener al avatar fijo
        root_x = self.root.winfo_x()
        root_width = self.root.winfo_width()
        right_edge = root_x + root_width
        
        music_visible = self.frame_music.winfo_ismapped()

        if song_data:
            self.lbl_song.config(text=f"{song_data['title']}")
            if song_data.get('cover_img'):
                self.lbl_cover.config(image=song_data['cover_img'])
                # IMPORTANTE: Mantener referencia para evitar garbage collection
                self.lbl_cover.image = song_data['cover_img']
            
            if not music_visible:
                self.frame_music.pack(side='right', padx=(0, 5))
            
            # Forzamos actualización para calcular el nuevo ancho
            self.root.update_idletasks()
            new_width = self.root.winfo_reqwidth()
            new_height = self.root.winfo_reqheight()
            
            # Seguridad: Evitar crash por dimensiones inválidas en el renderizado
            if new_width < 10 or new_height < 10: return

            new_x = right_edge - new_width
            self.root.geometry(f"{new_width}x{new_height}+{new_x}+{self.root.winfo_y()}")
        else:
            if music_visible:
                self.frame_music.pack_forget()
                # Forzamos actualización para calcular el nuevo ancho
                self.root.update_idletasks()
                new_width = self.root.winfo_reqwidth()
                new_height = self.root.winfo_reqheight()
                new_x = right_edge - new_width
                self.root.geometry(f"{new_width}x{new_height}+{new_x}+{self.root.winfo_y()}")

    def abrir_panel_mando(self, event=None):
        """ Invoca o reactiva el HUB de control """
        # Si ya existe la ventana, solo la mostramos
        if hasattr(self, 'settings_window') and self.settings_window.window.winfo_exists():
            self.settings_window.window.deiconify()
            self.settings_window.window.lift()
            self.settings_window.window.attributes("-topmost", True)
        else:
            # Si no existe (primera vez), se crea
            self.settings_window = BlitzoSettings(self)

    def reproducir_respuesta(self, texto):
        """ Descarga y reproduce la voz de Alonso [cite: 2026-01-05] """
        self.hablando = True
        try:
            res = requests.post(f"{SERVER_URL}/get_voice", json={"texto": texto}, stream=True)
            if res.status_code == 200:
                # OPTIMIZACIÓN: Carga directa en memoria RAM (sin disco)
                audio_data = io.BytesIO(res.content)
                # Usamos Sound en lugar de music para no cortar el reproductor
                sound = pygame.mixer.Sound(audio_data)
                channel = sound.play()
                while channel.get_busy():
                    time.sleep(0.1)
        except Exception as e:
            print(f"[ERROR]: Fallo en audio: {e}")
        self.hablando = False
    

    def crear_bandeja(self):
        """ Configura el icono en la barra de tareas """
        try:
            # Usar logo.png que funciona correctamente
            icon_img = Image.open(resource_path("logo.png"))

            menu_options = (
                item('Abrir Panel de Mando', self.invocar_settings_desde_tray),
                item('⏯ Play/Pause', self.tray_play_pause),
                item('⏭ Siguiente', self.tray_next),
                item('⏮ Anterior', self.tray_prev),
                item('Cerrar Sistema Total', self.terminar_todo)
            )
            self.tray_icon = pystray.Icon("Blitzo", icon_img, "Blitzo Centinela", menu_options)
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception as e:
            print(f"[ERROR BANDEJA]: {e}")

    def tray_play_pause(self, *args):
        if keyboard and keyboard.is_pressed('delete'): return
        if hasattr(self, 'settings_window'):
            self.root.after(0, self.settings_window.play_pause_music)

    def tray_next(self, *args):
        if keyboard and keyboard.is_pressed('delete'): return
        if hasattr(self, 'settings_window'):
            self.root.after(0, self.settings_window.next_song)

    def tray_prev(self, *args):
        if keyboard and keyboard.is_pressed('delete'): return
        if hasattr(self, 'settings_window'):
            self.root.after(0, self.settings_window.prev_song)
            
    def tray_vol_up(self, *args):
        if hasattr(self, 'settings_window'):
            self.root.after(0, self.settings_window.volume_up_internal)

    def tray_vol_down(self, *args):
        if hasattr(self, 'settings_window'):
            self.root.after(0, self.settings_window.volume_down_internal)

    def tray_stop(self, *args):
        if hasattr(self, 'settings_window'):
            self.root.after(0, self.settings_window.stop_music_internal)

    def invocar_settings_desde_tray(self, *args):
        """ Llama al panel desde el hilo principal """
        self.root.after(0, self.abrir_panel_mando)

    def terminar_todo(self, *args):
        """ Apagado completo """
        if hasattr(self, 'tray_icon'):
            self.tray_icon.stop()
        self.root.after(0, self.root.destroy)

class BlitzoSettings:
    def _update_player_ui_on_song_change(self):
        try:
            song = self.playlist_data[self.current_song_index]
            path = os.path.abspath(song['path'])

            # Stop previous video
            self.detener_video_interno()

            # Update labels
            self.btn_play.config(text=" ⏸ ")
            
            if getattr(self, 'active_playlist_name', None):
                 self.lbl_cancion_actual.config(text=f"LISTA: {self.active_playlist_name}")
            else:
                 self.lbl_cancion_actual.config(text=f"▶ {song['title']} - {song['artist']}")

            self.lbl_player_info.config(text=f"{song['title']}\n{song['artist']}")
            self.lbl_player_time.config(text="00:00 / --:--")

            # Highlight in list
            if hasattr(self, 'lb_playlist_player_songs') and self.lb_playlist_player_songs.winfo_exists():
                self.lb_playlist_player_songs.selection_clear(0, tk.END)
                self.lb_playlist_player_songs.selection_set(self.current_song_index)
                self.lb_playlist_player_songs.see(self.current_song_index)

            # Update cover art or video
            video_path = song.get('video_path')
            if video_path and os.path.exists(video_path) and cv2:
                self.playing_video = True
                self.lbl_cover_art.pack_forget()
                
                if hasattr(self, 'videoplayer') and self.videoplayer:
                    self.videoplayer.destroy()
                    
                w = self.frame_visual_player.winfo_width() or 480
                h = self.frame_visual_player.winfo_height() or 270
                
                self.videoplayer = SimpleVideoPlayer(self.frame_visual_player, video_path, width=w, height=h)
                self.videoplayer.pack(expand=True, fill="both")
                self.videoplayer.start(self.get_current_audio_time)
            else:
                self.playing_video = False
                if hasattr(self, 'videoplayer') and self.videoplayer: self.videoplayer.pack_forget()
                self.lbl_cover_art.pack(fill='both', expand=True)
                
                base_path_inner = os.path.splitext(path)[0]
                img_path = None
                if os.path.exists(base_path_inner + ".jpg"): img_path = base_path_inner + ".jpg"
                elif os.path.exists(base_path_inner + ".png"): img_path = base_path_inner + ".png"
                
                if img_path:
                    pil_img = Image.open(img_path)
                    self.window.update_idletasks() # Ensure widget dimensions are calculated
                    w = self.frame_visual_player.winfo_width()
                    h = self.frame_visual_player.winfo_height()
                    if w < 10: w = 480
                    if h < 10: h = 270
                    pil_img = pil_img.resize((w, h), Image.LANCZOS)
                    self.img_current_cover = ImageTk.PhotoImage(pil_img)
                    self.lbl_cover_art.config(image=self.img_current_cover)
                else:
                    self.lbl_cover_art.config(image=self.img_default_cover)
        except Exception:
            # This is expected if the player view is not active.
            pass

    def __init__(self, visor_instancia):
        self.visor = visor_instancia
        self.window = tk.Toplevel()
        self.window.overrideredirect(True)
        self.window.attributes("-topmost", True) 
        
        # --- TEMA VISUAL Y FONDOS (Definir antes de usar) ---
        self.themes = THEMES
        self.current_theme_name = "default"
        self.BACKGROUNDS_DIR = os.path.join(get_user_data_dir(), "fondos")
        if not os.path.exists(self.BACKGROUNDS_DIR):
            os.makedirs(self.BACKGROUNDS_DIR)

        # Ahora sí, cargar configuración
        self._load_config()

        # Usar los valores cargados/por defecto para establecer la geometría
        theme_config = self.themes.get(self.current_theme_name, self.themes['default'])
        self.window.geometry(f"{theme_config['width']}x{theme_config['height']}")
        self.window.configure(bg="#0f0f0f")
        
        self.color_tema = theme_config["primary"]
        self.color_secundario = theme_config["secondary"]

        # --- GESTIÓN DE PERFILES ---
        self.PROFILE_FILE = os.path.join(get_user_data_dir(), "blitzo_profile.json")
        self.SEQUENCES_FILE = os.path.join(get_user_data_dir(), "blitzo_sequences.json")
        self.usuario_activo = "comandante" # Fallback

        # --- VARIABLES DE MÚSICA ---
        self.playlist_data = []
        self.full_library_data = [] # Biblioteca completa (sin filtros)
        self.library_view_data = [] # Datos para la vista de biblioteca (respeta filtros)
        self.playlists = {} 
        self.current_song_index = 0
        self.is_playing = False
        self.loop_mode = False
        self.song_duration = 0
        self.active_playlist_name = None
        self.update_timer = None
        self.user_dragging = False
        self.progreso_var = tk.DoubleVar()
        self.seek_offset = 0
        self.last_sent_servo_angle = 180 # Posición inicial para el servo (invertido)
        self.playing_video = False
        self.drag_start_index = None # Para drag-drop de playlists
        
        self.PLAYLISTS_FILE = os.path.join(get_user_data_dir(), "blitzo_playlists.json")
        self.cargar_playlists_guardadas()
        
        # --- INTEGRACIÓN WINDOWS MEDIA ---
        self.smtc_handler = SMTCIntegration(self)
        self.system_controller = SystemController(app_controller=self)
        
        # La carpeta de música se define al cargar el perfil
        self.iniciar_centinela()
        self.iniciar_poller_remoto() # <--- NUEVO: Iniciar escucha de comandos remotos

        # 🔥 PRIMERO: Definimos las variables de tiempo (Evita el error de 'mes_visual')
        self.mes_visual = datetime.now().month
        self.anio_visual = datetime.now().year
        self.dia_seleccionado = datetime.now().day

        # --- VARIABLES DE HISTORIAS ---
        self.current_stories_view = 'chars' # 'chars' o 'stories'
        self.search_timer_stories = None
        
        self.snake_running = False
        self.tetris_running = False

        # --- BARRA DE TÍTULO ---
        # --- VARIABLES DE JOYSTICK Y ARDUINO ---
        self.joystick_estado = {"direccion": "Centro", "click": False, "pot": 0, "rfid": "0"}
        self.joystick_estado_anterior = self.joystick_estado.copy()
        self.joystick_port = 'COM7' # Puerto del Arduino, cambiar si es necesario
        self.joystick_click_start_time = None # Para detectar pulsación larga
        self.joystick_long_press_action_done = False # Para evitar acción duplicada
        self.last_game_active_time = 0 # Para cooldown post-juego
        self.arduino_serial = None # Objeto para comunicación serial
        self.arduino_paused = False

        # --- Iniciar hilos de fondo para Arduino ---
        if serial:
            threading.Thread(target=self._arduino_comm_thread, daemon=True).start()
            self.window.after(50, self._joystick_game_poll)
            self.window.after(5000, self._update_arduino_time) # Enviar hora al LCD

        self.top_bar = tk.Frame(self.window, bg='#1a1a1a', height=35, bd=0)
        self.top_bar.pack(fill='x', side='top')
        
        tk.Label(self.top_bar, text=" BLITZO COMMAND HUB ", fg=self.color_tema, 
                 bg="#1a1a1a", font=("Consolas", 10, "bold")).pack(side='left', padx=10)

        self.btn_close = tk.Button(self.top_bar, text=" ESC [X] ", bg="#1a1a1a", fg="#666", 
                                 bd=0, font=("Consolas", 9), padx=15,
                                 activebackground="red", activeforeground="white",
                                 command=self.cerrar_panel_y_limpiar)
        self.btn_close.pack(side='right', fill='y')

        self.top_bar.bind("<Button-1>", self.iniciar_movimiento)
        self.top_bar.bind("<B1-Motion>", self.movimiento_ventana)

        # --- CONTENEDOR Y NOTEBOOK ---
        self.main_container = tk.Frame(self.window, bg='black', bd=2, 
                                     highlightbackground=self.color_tema, highlightthickness=1)
        self.main_container.place(relx=0.5, rely=0.55, anchor='center', width=950, height=650)

        # --- LÓGICA DE ARRANQUE SEGÚN PERFIL ---
        if os.path.exists(self.PROFILE_FILE):
            self.cargar_interfaz_desde_perfil()
        else:
            self.mostrar_login_perfil()
        
        # --- CONFIGURACIÓN DEL FONDO ---
        self._set_background()

    def pausar_arduino(self):
        """ Cierra la conexión serial para permitir subida de código """
        self.arduino_paused = True
        if self.arduino_serial and self.arduino_serial.is_open:
            try: self.arduino_serial.close()
            except: pass
        self.arduino_serial = None

    def reanudar_arduino(self):
        """ Reactiva la lectura de sensores """
        self.arduino_paused = False

    def _send_to_arduino(self, command):
        """ Envía un comando de forma segura al Arduino. """
        if self.arduino_serial and self.arduino_serial.is_open:
            try:
                self.arduino_serial.write(command.encode('utf-8'))
            except serial.SerialException:
                print("[ARDUINO] Escribir en Arduino falló. Conexión perdida.")
                self.arduino_serial = None

    def _update_arduino_time(self):
        """ Envía periódicamente la hora actual al Arduino. """
        current_time = time.strftime("%H:%M:%S")
        self._send_to_arduino(f"T:{current_time}\n")
        self.window.after(5000, self._update_arduino_time) # Repetir cada 5 segundos

    def _arduino_comm_thread(self):
        """
        Gestiona la conexión y lectura de datos del Arduino en un hilo.
        """
        while True: # Intenta reconectar si falla
            if self.arduino_paused:
                time.sleep(1)
                continue

            try:
                print(f"[ARDUINO] Intentando conectar en puerto {self.joystick_port}...")
                self.arduino_serial = serial.Serial(self.joystick_port, 9600, timeout=1)
                print("[ARDUINO] Conexión establecida.")
                time.sleep(2)

                while self.arduino_serial.is_open:
                    linea_de_datos = self.arduino_serial.readline().decode('utf-8').strip()
                    if linea_de_datos:
                        # El comando de aplauso y el potenciómetro se han eliminado del Arduino.
                        # El comando de aplauso sigue eliminado, pero el potenciómetro se ha restaurado.
                        try:
                            partes = linea_de_datos.split(',')
                            valor_x = int(partes[0].split(':')[1])
                            valor_y = int(partes[1].split(':')[1])
                            valor_boton = int(partes[2].split(':')[1])
                            valor_pot = int(partes[3].split(':')[1])
                            valor_rfid = partes[4].split(':')[1].strip()

                            UMBRAL_BAJO, UMBRAL_ALTO = 400, 600
                            direccion_y = "Izquierda" if valor_y > UMBRAL_ALTO else "Derecha" if valor_y < UMBRAL_BAJO else ""
                            direccion_x = "Abajo" if valor_x > UMBRAL_ALTO else "Arriba" if valor_x < UMBRAL_BAJO else ""
                            
                            self.joystick_estado["direccion"] = "-".join(filter(None, [direccion_y, direccion_x])) or "Centro"
                            self.joystick_estado["click"] = (valor_boton == 0)
                            self.joystick_estado["pot"] = valor_pot
                            self.joystick_estado["rfid"] = valor_rfid
                        except (ValueError, IndexError):
                            pass # Ignora líneas corruptas o que no son de sensores
            except serial.SerialException:
                print(f"[ARDUINO] No se pudo conectar a {self.joystick_port}. Reintentando en 5s.")
                if self.arduino_serial:
                    try: self.arduino_serial.close()
                    except: pass
                self.arduino_serial = None
                time.sleep(5)
            except Exception as e:
                print(f"[ARDUINO] Error inesperado: {e}")
                if self.arduino_serial:
                    try: self.arduino_serial.close()
                    except: pass
                self.arduino_serial = None
                time.sleep(5)

    def _joystick_game_poll(self):
        """
        Revisa el estado del joystick a intervalos cortos y aplica los controles
        al juego que esté activo o al reproductor de música.
        """
        direccion = self.joystick_estado['direccion']
        click = self.joystick_estado['click']
        pot_valor = self.joystick_estado['pot']
        rfid_uid = self.joystick_estado.get('rfid', "0")
        
        dir_anterior = self.joystick_estado_anterior['direccion']
        click_anterior = self.joystick_estado_anterior['click']
        rfid_anterior = self.joystick_estado_anterior.get('rfid', "0")

        # --- Lógica de Cooldown para juegos ---
        is_game_running_now = self.snake_running or self.tetris_running or self.si_running
        if is_game_running_now:
            self.last_game_active_time = time.time()
        
        is_in_game_or_cooldown = (time.time() - self.last_game_active_time) < 3

        # --- Procesar RFID ---
        # Actúa solo si se presenta una nueva tarjeta (UID no es "0" y es diferente al anterior)
        if rfid_uid != "0" and rfid_uid != rfid_anterior:
            if not is_in_game_or_cooldown:
                print(f"[RFID] Tarjeta detectada: {rfid_uid}. Iniciando música.")
                self.play_pause_music()

        # --- Procesar movimiento ---
        if is_in_game_or_cooldown:
            # Controles de Juego (solo en cambio de estado)
            if direccion != dir_anterior:
                if self.snake_running:
                    if "Izquierda" in direccion: self.cambiar_dir_snake("Left")
                    elif "Derecha" in direccion: self.cambiar_dir_snake("Right")
                    elif "Arriba" in direccion: self.cambiar_dir_snake("Up")
                    elif "Abajo" in direccion: self.cambiar_dir_snake("Down")
                elif self.tetris_running:
                    if "Izquierda" in direccion: self.mover_tetris(-1, 0)
                    elif "Derecha" in direccion: self.mover_tetris(1, 0)
                    elif "Abajo" in direccion: self.mover_tetris(0, 1)
                    elif "Arriba" in direccion: self.rotar_tetris()
                elif self.si_running:
                    if "Izquierda" in direccion: self.mover_nave_si(-1)
                    elif "Derecha" in direccion: self.mover_nave_si(1)
        else:
            # Controles de Música
            # El potenciómetro ahora controla el volumen
            pot_anterior = self.joystick_estado_anterior.get('pot', 0)
            if abs(pot_valor - pot_anterior) > 5: # Umbral para evitar fluctuaciones
                volumen = (pot_valor / 1023.0) * 100.0
                self.ajustar_volumen(volumen)
                if hasattr(self, 'vol_slider'):
                    self.vol_slider.set(volumen)
            
            # Cambio de canción (solo en cambio de estado)
            if direccion != dir_anterior:
                if "Arriba" in direccion: self.next_song()      # Derecha Físico -> Siguiente
                elif "Abajo" in direccion: self.prev_song()      # Izquierda Físico -> Anterior

        # --- Procesar click (con detección de pulsación corta y larga) ---
        if click and not click_anterior:
            self.joystick_click_start_time = time.time()
            self.joystick_long_press_action_done = False

        if click and self.joystick_click_start_time is not None:
            if not self.joystick_long_press_action_done and (time.time() - self.joystick_click_start_time > 5):
                if not is_in_game_or_cooldown:
                    self.visor.actualizar_musica_overlay(None)
                self.joystick_long_press_action_done = True

        if not click and click_anterior:
            if self.joystick_click_start_time is not None and not self.joystick_long_press_action_done:
                if is_in_game_or_cooldown:
                    if self.tetris_running: self.rotar_tetris()
                    elif self.si_running: self.disparar_si()
                else:
                    self.play_pause_music()
            self.joystick_click_start_time = None
            self.joystick_long_press_action_done = False

        self.joystick_estado_anterior = self.joystick_estado.copy()
        self.window.after(50, self._joystick_game_poll)

    def _load_config(self):
        try:
            config_path = os.path.join(get_user_data_dir(), "blitzo_config.json")
            if os.path.exists(config_path):
                with open(config_path, "r") as f:
                    config = json.load(f)
                
                # Cargar y validar tema
                self.current_theme_name = config.get("theme", "default")
                if self.current_theme_name not in self.themes:
                    self.current_theme_name = "default"
                
                theme_settings = self.themes[self.current_theme_name]
                self.color_tema = theme_settings["primary"]
                self.color_secundario = theme_settings["secondary"]

        except Exception as e:
            print(f"Error al cargar configuración de tema: {e}")

    def set_theme(self, theme_name):
        theme = self.themes.get(theme_name)
        if theme:
            self.current_theme_name = theme_name
            
            # 1. Guardar configuración inmediatamente
            self.guardar_configuracion()
            
            # 2. Destruir la ventana actual (IMPORTANTE: destroy, no withdraw)
            self.window.destroy()
            
            # 3. Eliminar la referencia en el visor para que sepa que debe crear una nueva
            if hasattr(self.visor, 'settings_window'):
                del self.visor.settings_window
            
            # Actualizar visuales del overlay inmediatamente
            self.visor.update_theme_visuals(self.themes[theme_name])
            
            # 4. Programar la reapertura (esto creará una instancia nueva desde cero)
            self.visor.root.after(200, self.visor.abrir_panel_mando)
        else:
            self.insertar_mensaje(f"Tema '{theme_name}' no encontrado. Temas disponibles: {', '.join(self.themes.keys())}", "blitzo")

    def _update_theme(self):
        # Actualiza todos los widgets que dependen de los colores del tema
        try:
            # --- General ---
            self.main_container.config(highlightbackground=self.color_tema)
            if self.top_bar.winfo_children():
                self.top_bar.winfo_children()[0].config(fg=self.color_tema)
            
            style = ttk.Style()
            style.map("TNotebook.Tab", background=[("selected", self.color_tema)])

            # --- Chat ---
            if hasattr(self, 'chat_display'):
                self.chat_display.tag_configure("blitzo", foreground=self.color_tema)
                self.chat_display.tag_configure("usuario", foreground=self.color_secundario)
                self.entry_msg.config(insertbackground=self.color_tema)
                self.btn_send.config(bg=self.color_secundario)

            # --- Recargar pestañas para aplicar cambios visuales ---
            if hasattr(self, 'notebook') and self.notebook.winfo_exists():
                current_tab_index = self.notebook.index(self.notebook.select())
                
                # Guardar estados importantes antes de recargar
                music_query = self.ent_search_music.get() if hasattr(self, 'ent_search_music') else ""
                stories_query = self.ent_search_stories.get() if hasattr(self, 'ent_search_stories') else ""
                keep_content = self.ent_nota.get() if hasattr(self, 'ent_nota') else ""


                # Recargar las pestañas que existen
                if hasattr(self, 'tab_chat'): self.setup_chat()
                if hasattr(self, 'tab_music'): self.setup_music_tab()
                if hasattr(self, 'tab_keep'): self.setup_keep_tab()
                if hasattr(self, 'tab_lists'): self.setup_lists_tab()
                if hasattr(self, 'tab_calendar'): self.setup_calendar_tab()
                if hasattr(self, 'tab_stories'): self.setup_stories_tab()
                if hasattr(self, 'tab_extras'): self.setup_extras_tab()
                if hasattr(self, 'tab_settings'): self.setup_sistema()
                
                # Restaurar pestaña y estados
                self.notebook.select(current_tab_index)
                
                if hasattr(self, 'ent_search_music'):
                    self.ent_search_music.insert(0, music_query)
                    if music_query: self.ejecutar_filtro()
                
                if hasattr(self, 'ent_search_stories'):
                    self.ent_search_stories.insert(0, stories_query)
                    if stories_query: self.ejecutar_filtro_historias()

                if hasattr(self, 'ent_nota'):
                    self.ent_nota.insert(0, keep_content)


        except Exception as e:
            print(f"Error actualizando tema: {e}")
            import traceback
            traceback.print_exc()
        
        self._set_background()

    def _set_background(self):
        try:
            theme_config = self.themes.get(self.current_theme_name, self.themes['default'])
            bg_filename = theme_config.get("background")

            if not bg_filename:
                if hasattr(self, 'fondo_label'):
                    self.fondo_label.config(image=None)
                return

            local_bg_path = os.path.join(self.BACKGROUNDS_DIR, bg_filename)

            # Si no existe localmente, intentar descargarlo
            if not os.path.exists(local_bg_path):
                # Si es el fondo por defecto, intentar copiarlo desde los recursos locales primero
                if bg_filename == "fondo.jpg":
                    default_path = resource_path("fondo.jpg")
                    if os.path.exists(default_path):
                        shutil.copy2(default_path, local_bg_path)
                
                # Si sigue sin existir (porque no era el default o el default no estaba), descargar
                if not os.path.exists(local_bg_path):
                    self.insertar_mensaje(f"Descargando fondo '{bg_filename}'...", "blitzo")
                    self._download_background(bg_filename)

            # Usar el fondo local si existe, si no, el de fallback de recursos
            ruta_fondo = local_bg_path if os.path.exists(local_bg_path) else resource_path("fondo.jpg")

            win_w = self.window.winfo_width()
            win_h = self.window.winfo_height()
            
            # PROTECCIÓN TÁCTICA: Si el sistema aún no ha calculado el tamaño real, 
            # usamos los valores del tema para evitar que Image.resize falle con 0 o 1.
            if win_w <= 1 or win_h <= 1: 
                win_w = theme_config['width']
                win_h = theme_config['height']

            img_raw = Image.open(ruta_fondo)
            img_resizada = img_raw.resize((win_w, win_h), Image.LANCZOS)
            self.bg_img = ImageTk.PhotoImage(img_resizada)

            if not hasattr(self, 'fondo_label'):
                self.fondo_label = tk.Label(self.window, image=self.bg_img, bd=0)
                self.fondo_label.place(x=0, y=35, relwidth=1, relheight=1)
            else:
                self.fondo_label.config(image=self.bg_img)
            
            self.fondo_label.lower() 
        except Exception as e:
            print(f"Error al establecer fondo: {e}")
            if hasattr(self, 'fondo_label'):
                self.fondo_label.config(image=None)

    def _download_background(self, filename):
        try:
            url = f"{SERVER_URL}/get_background/{filename}"
            res = requests.get(url, stream=True, timeout=20)
            if res.status_code == 200:
                with open(os.path.join(self.BACKGROUNDS_DIR, filename), 'wb') as f:
                    shutil.copyfileobj(res.raw, f)
                print(f"Fondo '{filename}' descargado correctamente.")
                # Una vez descargado, intentar ponerlo de nuevo
                self.window.after(100, self._set_background)
            else:
                print(f"Error: No se pudo descargar el fondo '{filename}' (Código: {res.status_code})")
                self.insertar_mensaje(f"No se pudo encontrar el fondo '{filename}' en el servidor.", "blitzo")
        except Exception as e:
            print(f"Excepción al descargar fondo: {e}")

    def mostrar_login_perfil(self):
        """ Muestra la pantalla de acceso si no hay perfil guardado """
        # Limpiar contenedor
        for widget in self.main_container.winfo_children(): widget.destroy()
        
        frame_login = tk.Frame(self.main_container, bg="black")
        frame_login.place(relx=0.5, rely=0.5, anchor="center")
        
        tk.Label(frame_login, text="IDENTIFÍQUESE, USUARIO", fg=self.color_tema, bg="black", 
                 font=("Consolas", 14, "bold")).pack(pady=(0, 20))
        
        tk.Label(frame_login, text="Ingrese nombre de perfil:", fg="#666", bg="black", 
                 font=("Arial", 10)).pack(anchor="w")
        
        # --- MEJORA VISUAL DE LA BARRA DE LOGIN ---
        container_entry = tk.Frame(frame_login, bg=self.color_tema, padx=2, pady=2) # Borde tema
        container_entry.pack(fill="x", pady=10)
        
        self.ent_perfil = tk.Entry(container_entry, bg="#111", fg="white", insertbackground=self.color_tema, 
                                   font=("Consolas", 14, "bold"), bd=0, justify='center')
        self.ent_perfil.pack(fill="x", ipady=8) # Más altura interna
        self.ent_perfil.bind("<Return>", lambda e: self.validar_perfil_servidor())
        self.ent_perfil.focus_force() # Poner el foco automáticamente
        
        # --- IP CONFIG FRAME (OCULTO) ---
        self.frame_ip = tk.Frame(frame_login, bg="black")
        
        tk.Label(self.frame_ip, text="IP DEL SERVIDOR:", fg="#666", bg="black", font=("Arial", 10)).pack(anchor="w")
        container_ip = tk.Frame(self.frame_ip, bg=self.color_tema, padx=2, pady=2)
        container_ip.pack(fill="x", pady=5)
        
        self.ent_ip = tk.Entry(container_ip, bg="#111", fg="white", insertbackground=self.color_tema,
                               font=("Consolas", 12), bd=0, justify='center')
        self.ent_ip.pack(fill="x", ipady=5)
        self.ent_ip.bind("<Return>", lambda e: self.guardar_ip_config())
        
        self.lbl_error_login = tk.Label(frame_login, text="", fg="red", bg="black", font=("Arial", 9))
        self.lbl_error_login.pack(pady=5)
        
        btn_acceder = tk.Button(frame_login, text=" ACCEDER AL SISTEMA ", bg=self.color_tema, fg="black",
                                font=("Consolas", 11, "bold"), command=self.validar_perfil_servidor)
        btn_acceder.pack(fill="x", pady=10)

    def guardar_ip_config(self):
        ip = self.ent_ip.get().strip()
        if ip:
            if not ip.startswith("http://") and not ip.startswith("https://"):
                ip = f"http://{ip}"
            
            global SERVER_URL
            SERVER_URL = ip
            
            try:
                ip_file = os.path.join(get_user_data_dir(), "server_ip.txt")
                with open(ip_file, "w") as f:
                    f.write(ip)
                self.lbl_error_login.config(text="IP Guardada. Intente acceder.", fg="green")
                self.frame_ip.pack_forget()
                self.ent_perfil.focus_force()
            except Exception as e:
                self.lbl_error_login.config(text=f"Error: {e}", fg="red")

    def validar_perfil_servidor(self):
        if self.frame_ip.winfo_ismapped():
            self.guardar_ip_config()
            return

        nombre = self.ent_perfil.get().strip()
        
        if nombre == "ipconfig":
            self.frame_ip.pack(after=self.ent_perfil.master, fill="x", pady=10)
            self.ent_perfil.delete(0, tk.END)
            self.ent_ip.focus_force()
            self.lbl_error_login.config(text="Modo configuración IP activado", fg="yellow")
            return
            
        if not nombre: return

        # Ejecutar la validación en un thread secundario para no bloquear la UI
        def validar_en_thread():
            try:
                # Enviamos el nombre al servidor para validar
                res = requests.post(f"{SERVER_URL}/get_profile", json={"nombre": nombre}, timeout=5)

                if res.status_code == 200:
                    data = res.json()
                    if data.get("status") == "ok":
                        # Guardar JSON local con los permisos
                        with open(self.PROFILE_FILE, "w", encoding="utf-8") as f:
                            json.dump(data["config"], f)

                        # Activamos la escucha del visor
                        self.visor.escucha_activa = True
                        # Cargar interfaz real - debe hacerse en el thread principal
                        self.window.after(0, self.cargar_interfaz_desde_perfil)
                    else:
                        self.window.after(0, lambda: self.lbl_error_login.config(text=data.get("mensaje", "Perfil no autorizado.")))
                else:
                    self.window.after(0, lambda: self.lbl_error_login.config(text="Error de conexión con el servidor."))
            except Exception as e:
                print(f"Error login: {e}")
                self.window.after(0, lambda: self.lbl_error_login.config(text="El núcleo no responde."))

        # Iniciar el thread
        thread = threading.Thread(target=validar_en_thread, daemon=True)
        thread.start()

    def cargar_interfaz_desde_perfil(self):
        # Limpiar login si existe
        for widget in self.main_container.winfo_children(): widget.destroy()
        
        # Leer configuración local
        permisos = {}
        try:
            with open(self.PROFILE_FILE, "r", encoding="utf-8") as f:
                config = json.load(f)
                permisos = config.get("permisos", {})
                self.usuario_activo = config.get("perfil", "comandante")
                
                # --- CONFIGURACIÓN DE CARPETA MUSICAL POR PERFIL ---
                self.MUSIC_LIB_DIR = os.path.join(get_user_data_dir(), "biblioteca_musical", self.usuario_activo)
                if not os.path.exists(self.MUSIC_LIB_DIR):
                    os.makedirs(self.MUSIC_LIB_DIR)

                # --- RECARGAR PLAYLISTS DEL SERVIDOR PARA ESTE PERFIL ---
                self.cargar_playlists_guardadas()
        except:
            self.mostrar_login_perfil()
            return

        # Calcular ancho de pestañas para llenar la barra superior
        theme_config = self.themes.get(self.current_theme_name, self.themes['default'])
        win_width = theme_config['width']
        num_tabs = 8 # Chat, Music, Notes, Lists, Calendar, Stories, Extras, System
        tab_char_width = int((win_width / num_tabs) / 9) # Aprox px a chars

        style = ttk.Style()
        style.theme_use('default')
        style.configure("TNotebook", background="black", borderwidth=0)
        style.configure("TNotebook.Tab", background="#333", foreground="white", padding=[5, 4], width=tab_char_width, anchor="center")
        style.map("TNotebook.Tab", background=[("selected", self.color_tema)])
        
        # --- ESTILO DEL COMBOBOX (FILTRO ARTISTA) ---
        style.map('TCombobox',
          fieldbackground=[('readonly', '#111')],
          selectbackground=[('readonly', '#111')],
          selectforeground=[('readonly', self.color_tema)],
          background=[('readonly', '#222')],
          foreground=[('readonly', 'white')]
          )
        self.window.option_add('*TCombobox*Listbox.background', '#111')
        self.window.option_add('*TCombobox*Listbox.foreground', 'white')
        self.window.option_add('*TCombobox*Listbox.selectBackground', self.color_tema)
        self.window.option_add('*TCombobox*Listbox.selectForeground', 'black')
        
        self.notebook = ttk.Notebook(self.main_container)
        self.notebook.pack(fill='both', expand=True)
        
        # Desactivar navegación de pestañas con flechas
        self.notebook.bind("<Left>", lambda e: "break")
        self.notebook.bind("<Right>", lambda e: "break")
        self.notebook.bind("<Up>", lambda e: "break")
        self.notebook.bind("<Down>", lambda e: "break")

        # --- CARGA DINÁMICA DE PESTAÑAS SEGÚN JSON ---
        
        # 1. CHAT (Por defecto suele ir, pero lo validamos)
        self.tab_chat = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_chat, text=" 💬 CHAT IA ")
        self.setup_chat()
        self.insertar_mensaje(f"PERFIL CARGADO: {config.get('perfil', 'Unknown')}", "blitzo")

        # 2. MÚSICA
        self.tab_music = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_music, text=" 🎵 MUSIC ")
        self.setup_music_tab()

        # 3. NOTAS
        self.tab_keep = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_keep, text=" 📝 NOTAS ")
        self.setup_keep_tab()

        # 7. LISTAS (NUEVO MÓDULO)
        self.tab_lists = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_lists, text=" ✅ LISTAS ")
        self.setup_lists_tab()

        # 4. CALENDARIO
        self.tab_calendar = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_calendar, text=" 📅 CALENDARIO ")
        self.setup_calendar_tab()
            
        # 6. HISTORIAS (NUEVO MÓDULO)
        self.tab_stories = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_stories, text=" 📖 HISTORIAS ")
        self.setup_stories_tab()

        # 8. EXTRAS
        self.tab_extras = tk.Frame(self.notebook, bg="black")
        self.notebook.add(self.tab_extras, text=" 🧩 EXTRAS ")
        self.setup_extras_tab()

        # 5. SISTEMA (Configuración)
        self.tab_settings = tk.Frame(self.notebook, bg='black')
        self.notebook.add(self.tab_settings, text=" ⚙️ SISTEMA ")
        self.setup_sistema()

        self.notebook.bind("<<NotebookTabChanged>>", self.gestionar_cambio_pestaña)
        
        # Cargar historial solo si el chat está activo
        self.window.after(500, self.cargar_historial_inicial)

    def setup_calendario_visual(self):
        """ Calendario 2.0: Navegación de meses y estética BILW """
        for widget in self.tab_calendar.winfo_children():
            widget.destroy()

        # --- NAVEGACIÓN DE MESES ---
        nav_frame = tk.Frame(self.tab_calendar, bg="black")
        nav_frame.pack(fill='x', pady=5)

        tk.Button(nav_frame, text=" < ", command=self.mes_anterior, bg="#222", fg=self.color_tema, 
                  bd=0, font=("Consolas", 12, "bold"), padx=10).pack(side='left', padx=10)

        mes_nombre = calendar.month_name[self.mes_visual].upper()
        tk.Label(nav_frame, text=f"{mes_nombre} {self.anio_visual}", 
                 fg=self.color_tema, bg="black", font=("Consolas", 14, "bold")).pack(side='left', expand=True)

        tk.Button(nav_frame, text=" > ", command=self.mes_siguiente, bg="#222", fg=self.color_tema, 
                  bd=0, font=("Consolas", 12, "bold"), padx=10).pack(side='right', padx=10)

        self.paneles = tk.Frame(self.tab_calendar, bg="black")
        self.paneles.pack(fill='both', expand=True, padx=10, pady=5)

        # --- LADO IZQUIERDO: GRID DE DÍAS ---
        self.marco_izq = tk.Frame(self.paneles, bg="black", bd=2, highlightbackground=self.color_tema, highlightthickness=1)
        self.marco_izq.pack(side='left', fill='both', expand=False, padx=5)

        self.grid_cal = tk.Frame(self.marco_izq, bg="black")
        self.grid_cal.pack(padx=10, pady=5)

        for i, letra in enumerate(["L", "M", "M", "J", "V", "S", "D"]):
            tk.Label(self.grid_cal, text=letra, fg="#666", bg="black", font=("Consolas", 10, "bold")).grid(row=0, column=i, pady=5)

        cal_engine = calendar.TextCalendar(calendar.MONDAY)
        semanas = cal_engine.monthdayscalendar(self.anio_visual, self.mes_visual)
        self.botones_dias = {}
        self.dots_dias = {} # Referencias a los indicadores de eventos

        for r, semana in enumerate(semanas):
            for c, dia in enumerate(semana):
                if dia != 0:
                    color_bg = "#111"
                    if dia == datetime.now().day and self.mes_visual == datetime.now().month:
                        color_bg = "#331a00"
                    
                    # Celda contenedora (Día + Punto)
                    cell = tk.Frame(self.grid_cal, bg="black")
                    cell.grid(row=r+1, column=c, padx=2, pady=2)
                    
                    btn = tk.Button(cell, text=str(dia), bg=color_bg, fg="white",
                                   font=("Consolas", 11, "bold"), width=4, bd=0,
                                   command=lambda d=dia: self.seleccionar_dia_tactico(d))
                    btn.pack(side='top', fill='x')
                    self.botones_dias[dia] = btn
                    
                    lbl_dot = tk.Label(cell, text="", fg=self.color_tema, bg="black", font=("Arial", 14, "bold"), height=1)
                    lbl_dot.pack(side='bottom', fill='x')
                    self.dots_dias[dia] = lbl_dot

        # --- LADO DERECHO: PANEL DE GESTIÓN DE MISIONES ---
        self.marco_der = tk.Frame(self.paneles, bg="black", bd=2, highlightbackground="#333", highlightthickness=1)
        self.marco_der.pack(side='right', fill='both', expand=True, padx=5)

        self.lbl_info_dia = tk.Label(self.marco_der, text=" SELECCIONE UN DÍA ", fg=self.color_tema, bg="#1a1a1a", font=("Consolas", 10, "bold"))
        self.lbl_info_dia.pack(fill='x')

        self.lista_tareas = tk.Text(self.marco_der, bg="black", fg=self.color_secundario, font=("Consolas", 10), bd=0, padx=10, pady=10, height=15)
        self.lista_tareas.pack(fill='both', expand=True)

        # --- BARRA DE ENTRADA MANUAL ---
        self.input_frame = tk.Frame(self.marco_der, bg="#111", pady=10, padx=10)
        self.input_frame.pack(fill='x', side='bottom')

        tk.Label(self.input_frame, text="MISIÓN:", fg="#666", bg="#111", font=("Consolas", 8)).grid(row=0, column=0, sticky='w')
        self.ent_mision = tk.Entry(self.input_frame, bg="black", fg="white", insertbackground=self.color_tema, bd=1, relief="flat")
        self.ent_mision.grid(row=0, column=1, columnspan=2, sticky='ew', pady=2)
        
        # 🔥 LA ORDEN CLAVE: Vincular la tecla Enter (Return) a la función de guardado
        self.ent_mision.bind("<Return>", lambda event: self.guardar_evento_manual())

        tk.Label(self.input_frame, text="HORA:", fg="#666", bg="#111", font=("Consolas", 8)).grid(row=1, column=0, sticky='w')
        
        # Contenedor para inputs de tiempo (H:M) con sistema de scroll
        f_time = tk.Frame(self.input_frame, bg="#111")
        f_time.grid(row=1, column=1, sticky='w', pady=2)
        
        self.cal_ent_h = self._crear_input_tiempo(f_time, "H", limit=24)
        self.cal_ent_m = self._crear_input_tiempo(f_time, "M", limit=60)
        
        self.cal_ent_h.delete(0, tk.END); self.cal_ent_h.insert(0, "12")
        self.cal_ent_m.delete(0, tk.END); self.cal_ent_m.insert(0, "00")
        
        # 🔥 También vinculamos el Enter en la hora por si Diana termina de escribir ahí
        self.cal_ent_h.bind("<Return>", lambda event: self.guardar_evento_manual())
        self.cal_ent_m.bind("<Return>", lambda event: self.guardar_evento_manual())
        
        self.input_frame.columnconfigure(1, weight=1)

        # Carga automática del día actual
        if self.mes_visual == datetime.now().month:
            self.seleccionar_dia_tactico(datetime.now().day)
            
        # Cargar indicadores visuales
        self.marcar_dias_con_misiones()

    def guardar_evento_manual(self):
        """ Envía la misión capturada al Core """
        mision = self.ent_mision.get().strip()
        try:
            h = int(self.cal_ent_h.get())
            m = int(self.cal_ent_m.get())
            hora = f"{h:02}:{m:02}"
        except: hora = "12:00"
        fecha = f"{self.dia_seleccionado}/{self.mes_visual}"
        
        if not mision: return

        def enviar():
            try:
                payload = {
                    "mision": mision, 
                    "fecha": fecha, 
                    "hora": hora, 
                    "dia": self.dia_seleccionado, 
                    "mes": self.mes_visual,
                    "perfil": self.usuario_activo # <--- IDENTIFICACIÓN
                }
                res = requests.post(f"{SERVER_URL}/blitzo_calendar", json=payload, timeout=10)
                if res.status_code == 200:
                    # Limpiar y refrescar visualmente
                    self.window.after(0, lambda: self.ent_mision.delete(0, 'end'))
                    self.window.after(0, lambda: self.seleccionar_dia_tactico(self.dia_seleccionado))
                    self.window.after(0, self.marcar_dias_con_misiones)
                    print(f"[SISTEMA]: Misión '{mision}' registrada en el servidor.")
            except Exception as e:
                print(f"[ERROR]: Fallo al sincronizar misión: {e}")

        threading.Thread(target=enviar, daemon=True).start()

    # --- MÓDULO DE HÁBITOS ---
    def abrir_habitos(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        
        # Variables de estado para hábitos
        if not hasattr(self, 'habits_data'): self.habits_data = []
        if not hasattr(self, 'current_habit_idx'): self.current_habit_idx = 0
        if not hasattr(self, 'habit_view_month'): self.habit_view_month = datetime.now().month
        if not hasattr(self, 'habit_view_year'): self.habit_view_year = datetime.now().year

        # --- HEADER ---
        header = tk.Frame(self.tab_extras, bg="black", pady=10)
        header.pack(fill='x', padx=20)
        
        # 1. Botones de acción a la derecha (primero para reservar espacio)
        btn_frame = tk.Frame(header, bg="black")
        btn_frame.pack(side='right')

        tk.Button(btn_frame, text=" + ", bg="#222", fg=self.color_secundario, bd=0, font=("Arial", 12, "bold"), width=3,
                  command=lambda: self.vista_crear_habito(None)).pack(side='left', padx=2)
        
        self.btn_edit_habit = tk.Button(btn_frame, text=" ✎ ", bg="#222", fg="white", bd=0, font=("Arial", 12, "bold"), width=3,
                  command=self.editar_habito_actual)
        self.btn_edit_habit.pack(side='left', padx=2)

        self.btn_del_habit = tk.Button(btn_frame, text=" 🗑 ", bg="#330000", fg="red", bd=0, font=("Arial", 12, "bold"), width=3,
                  command=self.borrar_habito_actual)
        self.btn_del_habit.pack(side='left', padx=2)

        # 2. Botón Volver a la izquierda
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=self.setup_extras_tab).pack(side='left')

        # 3. Navegación central (ocupa el resto)
        nav_frame = tk.Frame(header, bg="black")
        nav_frame.pack(side='left', fill='x', expand=True, padx=10)
        
        container_nav = tk.Frame(nav_frame, bg="black")
        container_nav.pack(anchor='center')
        
        tk.Button(container_nav, text=" < ", bg="#111", fg="white", bd=0, font=("Consolas", 14, "bold"), command=lambda: self.cambiar_habito(-1)).pack(side='left')
        self.lbl_habit_name = tk.Label(container_nav, text="CARGANDO...", fg=self.color_tema, bg="black", font=("Consolas", 18, "bold"))
        self.lbl_habit_name.pack(side='left', padx=15)
        tk.Button(container_nav, text=" > ", bg="#111", fg="white", bd=0, font=("Consolas", 14, "bold"), command=lambda: self.cambiar_habito(1)).pack(side='left')

        # --- CALENDARIO ---
        self.frame_habit_cal = tk.Frame(self.tab_extras, bg="black")
        self.frame_habit_cal.pack(fill='both', expand=True, padx=20, pady=10)
        
        self.cargar_habitos()

    def cargar_habitos(self):
        def _load():
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_habits", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    self.habits_data = res.json()
                    if self.current_habit_idx >= len(self.habits_data):
                        self.current_habit_idx = 0
                    self.window.after(0, self.renderizar_habito_actual)
            except: pass
        threading.Thread(target=_load, daemon=True).start()

    def cambiar_habito(self, delta):
        if not self.habits_data: return
        self.current_habit_idx = (self.current_habit_idx + delta) % len(self.habits_data)
        self.renderizar_habito_actual()

    def renderizar_habito_actual(self):
        for w in self.frame_habit_cal.winfo_children(): w.destroy()
        
        if not self.habits_data:
            self.lbl_habit_name.config(text="SIN HÁBITOS")
            tk.Label(self.frame_habit_cal, text="No hay hábitos configurados.\nCrea uno nuevo para empezar.", 
                     fg="#666", bg="black", font=("Arial", 14)).pack(expand=True)
            self.btn_del_habit.config(state='disabled')
            self.btn_edit_habit.config(state='disabled')
            return
        
        self.btn_del_habit.config(state='normal')
        self.btn_edit_habit.config(state='normal')
        habito = self.habits_data[self.current_habit_idx]
        self.lbl_habit_name.config(text=habito['nombre'].upper())
        
        # Navegación Mes Calendario
        cal_nav = tk.Frame(self.frame_habit_cal, bg="black")
        cal_nav.pack(fill='x', pady=5)
        
        mes_nombre = calendar.month_name[self.habit_view_month].upper()
        tk.Label(cal_nav, text=f"{mes_nombre} {self.habit_view_year}", fg="white", bg="black", font=("Arial", 12)).pack(side='top', expand=True)

        # Grid
        grid_frame = tk.Frame(self.frame_habit_cal, bg="black")
        grid_frame.pack(expand=True)
        
        dias_sem = ["LUN", "MAR", "MIE", "JUE", "VIE", "SAB", "DOM"]
        for i, d in enumerate(dias_sem):
            tk.Label(grid_frame, text=d, fg="#666", bg="black", font=("Arial", 10, "bold"), width=10).grid(row=0, column=i, pady=10)
            
        cal = calendar.monthcalendar(self.habit_view_year, self.habit_view_month)
        hoy = datetime.now()
        
        for r, semana in enumerate(cal):
            for c, dia in enumerate(semana):
                if dia == 0: continue
                
                fecha_str = f"{self.habit_view_year}-{self.habit_view_month:02}-{dia:02}"
                es_hoy = (dia == hoy.day and self.habit_view_month == hoy.month and self.habit_view_year == hoy.year)
                
                # Verificar si el hábito aplica a este día de la semana (c es 0-6, lunes-domingo)
                aplica = c in habito['dias']
                completado = fecha_str in habito.get('checks', [])
                items_dias = habito.get('items_dias', {})
                item_dia = items_dias.get(str(c), "")
                
                bg_color = "#111"
                fg_color = "#444"
                state = "disabled"
                cursor = "arrow"
                
                if aplica:
                    fg_color = "white"
                    state = "normal"
                    cursor = "hand2"
                    if completado:
                        bg_color = self.color_tema # Verde/Naranja según tema
                        fg_color = "black"
                
                if es_hoy:
                    # Borde especial para hoy
                    frame_dia = tk.Frame(grid_frame, bg="white", padx=1, pady=1)
                    frame_dia.grid(row=r+1, column=c, padx=5, pady=5)
                    parent = frame_dia
                else:
                    parent = grid_frame
                
                texto_btn = str(dia)
                f_size = 12
                h_btn = 3
                if item_dia:
                    texto_btn += f"\n{item_dia}"
                    f_size = 8
                    h_btn = 5
                
                btn = tk.Button(parent, text=texto_btn, bg=bg_color, fg=fg_color, 
                                font=("Arial", f_size, "bold"), width=10, height=h_btn, bd=0,
                                wraplength=75, justify='center',
                                state=state, cursor=cursor,
                                command=lambda f=fecha_str: self.toggle_check_habito(f))
                
                if es_hoy:
                    btn.pack(fill='both', expand=True)
                else:
                    btn.grid(row=r+1, column=c, padx=5, pady=5)

    def cambiar_mes_habito(self, delta):
        self.habit_view_month += delta
        if self.habit_view_month > 12:
            self.habit_view_month = 1
            self.habit_view_year += 1
        elif self.habit_view_month < 1:
            self.habit_view_month = 12
            self.habit_view_year -= 1
        self.renderizar_habito_actual()

    def toggle_check_habito(self, fecha):
        if not self.habits_data: return
        habito = self.habits_data[self.current_habit_idx]
        
        def enviar():
            try:
                requests.post(f"{SERVER_URL}/blitzo_habits/check", 
                              json={"id": habito['id'], "fecha": fecha, "perfil": self.usuario_activo})
                # Actualizar localmente para feedback rápido
                if fecha in habito.get('checks', []):
                    habito['checks'].remove(fecha)
                else:
                    if 'checks' not in habito: habito['checks'] = []
                    habito['checks'].append(fecha)
                self.window.after(0, self.renderizar_habito_actual)
            except: pass
        threading.Thread(target=enviar, daemon=True).start()

    def editar_habito_actual(self):
        if not self.habits_data: return
        habito = self.habits_data[self.current_habit_idx]
        self.vista_crear_habito(habito)

    def vista_crear_habito(self, habito_editar=None):
        for w in self.tab_extras.winfo_children(): w.destroy()
        
        titulo = "EDITAR HÁBITO" if habito_editar else "NUEVO HÁBITO"
        tk.Label(self.tab_extras, text=titulo, fg=self.color_tema, bg="black", font=("Consolas", 16, "bold")).pack(pady=20)
        
        tk.Label(self.tab_extras, text="NOMBRE:", fg="white", bg="black").pack()
        ent_nombre = tk.Entry(self.tab_extras, bg="#222", fg="white", insertbackground="white", font=("Arial", 12), justify="center")
        ent_nombre.pack(pady=5, ipadx=20, ipady=5)
        if habito_editar: ent_nombre.insert(0, habito_editar['nombre'])
        
        tk.Label(self.tab_extras, text="CONFIGURACIÓN DE DÍAS:", fg="white", bg="black").pack(pady=(20, 10))
        
        frame_dias = tk.Frame(self.tab_extras, bg="black")
        frame_dias.pack()
        
        dias = ["LUN", "MAR", "MIE", "JUE", "VIE", "SAB", "DOM"]
        vars_dias = []
        entries_items = []
        
        for i, d in enumerate(dias):
            row = tk.Frame(frame_dias, bg="black", pady=2)
            row.pack(fill='x')
            
            is_active = True
            item_text = ""
            if habito_editar:
                is_active = i in habito_editar['dias']
                item_text = habito_editar.get('items_dias', {}).get(str(i), "")
            
            var = tk.BooleanVar(value=is_active)
            vars_dias.append(var)
            
            chk = tk.Checkbutton(row, text=d, variable=var, bg="black", fg="white", 
                           selectcolor=self.color_tema, activebackground="black", activeforeground="white", width=5, anchor='w')
            chk.pack(side="left", padx=5)
            
            ent_item = tk.Entry(row, bg="#1a1a1a", fg="white", insertbackground="white", width=30)
            ent_item.insert(0, item_text)
            ent_item.pack(side="left", padx=5)
            entries_items.append(ent_item)
        
        def guardar():
            nombre = ent_nombre.get().strip()
            if not nombre: return
            
            dias_selec = [i for i, v in enumerate(vars_dias) if v.get()]
            items_dias = {str(i): e.get().strip() for i, e in enumerate(entries_items) if e.get().strip()}
            
            if not dias_selec: return
            
            def enviar():
                try:
                    payload = {"nombre": nombre, "dias": dias_selec, "items_dias": items_dias, "perfil": self.usuario_activo}
                    if habito_editar: payload["id"] = habito_editar["id"]
                    requests.post(f"{SERVER_URL}/blitzo_habits", json=payload)
                    self.window.after(0, self.abrir_habitos)
                except: pass
            threading.Thread(target=enviar, daemon=True).start()
            
        tk.Button(self.tab_extras, text=" GUARDAR ", bg=self.color_tema, fg="black", font=("Arial", 12, "bold"),
                  command=guardar).pack(pady=30, ipadx=20)
        
        tk.Button(self.tab_extras, text=" CANCELAR ", bg="#333", fg="white", bd=0,
                  command=self.abrir_habitos).pack()

    def borrar_habito_actual(self):
        if not self.habits_data: return
        habito = self.habits_data[self.current_habit_idx]
        
        def confirmar():
            def enviar():
                try:
                    requests.post(f"{SERVER_URL}/blitzo_habits/delete", 
                                  json={"id": habito['id'], "perfil": self.usuario_activo})
                    self.window.after(0, self.abrir_habitos)
                except: pass
            threading.Thread(target=enviar, daemon=True).start()

        self.mostrar_confirmacion_interna("BORRAR HÁBITO", f"¿Eliminar '{habito['nombre']}'?", confirmar)

    def setup_keep_tab(self):
        # --- BARRA DE ESCRITURA RÁPIDA ---
        self.input_keep_frame = tk.Frame(self.tab_keep, bg="#1a1a1a", pady=5)
        self.input_keep_frame.pack(side='top', fill='x', padx=20, pady=10)

        self.ent_nota = tk.Entry(self.input_keep_frame, bg="#222", fg="white", insertbackground=self.color_tema, bd=0, font=("Consolas", 11))
        self.ent_nota.pack(side='left', fill='x', expand=True, padx=5, ipady=5)
        self.ent_nota.bind("<Return>", lambda e: self.guardar_nota_manual())

        self.btn_save_note = tk.Button(self.input_keep_frame, text=" GUARDAR ", bg=self.color_secundario, fg="black", font=("Arial", 9, "bold"), bd=0, command=self.guardar_nota_manual)
        self.btn_save_note.pack(side='right', padx=5)

        self.txt_notas = tk.Text(self.tab_keep, bg="black", fg=self.color_secundario, 
                                font=("Consolas", 11), bd=0, padx=20, pady=10, 
                                state='disabled', wrap='word')
        self.txt_notas.pack(fill='both', expand=True)
        
        # Cargar notas automáticamente al iniciar
        self.refrescar_notas()

    def setup_stories_tab(self):
        """ Fase 1: Cuadrícula y Creación de Personajes """
        # --- BARRA SUPERIOR DE COMANDO ---
        self.stories_top = tk.Frame(self.tab_stories, bg="black", pady=10)
        self.stories_top.pack(fill='x', padx=20)
        
        btn_new_story = tk.Button(self.stories_top, text=" + NUEVA HISTORIA ", 
                                  bg="#222", fg=self.color_tema, font=("Consolas", 10, "bold"),
                                  bd=1, relief="flat", command=self.vista_nueva_historia)
        btn_new_story.pack(side='left', padx=5)
        
        btn_new_char = tk.Button(self.stories_top, text=" + NUEVO PERSONAJE ", 
                                 bg="#222", fg=self.color_secundario, font=("Consolas", 10, "bold"),
                                 bd=1, relief="flat", command=self.vista_crear_personaje)
        btn_new_char.pack(side='left', padx=5)

        # --- BARRA DE BÚSQUEDA HISTORIAS/PERSONAJES ---
        search_frame = tk.Frame(self.stories_top, bg="#1a1a1a", padx=5)
        search_frame.pack(side='right')
        tk.Label(search_frame, text="🔍", bg="#1a1a1a", fg="#555").pack(side='left')
        self.ent_search_stories = tk.Entry(search_frame, bg="#1a1a1a", fg="white", 
                                         insertbackground=self.color_tema, bd=0, 
                                         font=("Consolas", 10), width=20)
        self.ent_search_stories.pack(side='left', padx=5)
        self.ent_search_stories.bind("<KeyRelease>", self.filtrar_historias_ui)
        
        # --- ÁREA DE CONTENIDO DINÁMICO ---
        self.stories_content = tk.Frame(self.tab_stories, bg="black")
        self.stories_content.pack(fill='both', expand=True, padx=20, pady=10)
        
        self.vista_home_historias()

    def filtrar_historias_ui(self, event):
        if self.search_timer_stories:
            self.window.after_cancel(self.search_timer_stories)
        self.search_timer_stories = self.window.after(300, self.ejecutar_filtro_historias)

    def ejecutar_filtro_historias(self):
        query = self.ent_search_stories.get().lower()
        if self.current_stories_view == 'chars':
            self.vista_home_historias(query)
        elif self.current_stories_view == 'stories' and hasattr(self, 'current_char_view'):
            self.ver_historias_personaje(self.current_char_view, query)

    def vista_home_historias(self, query=""):
        """ Muestra la cuadrícula de personajes """
        self.current_stories_view = 'chars'
        for w in self.stories_content.winfo_children(): w.destroy()
        
        tk.Label(self.stories_content, text="PERSONAJES REGISTRADOS", fg="#666", bg="black", font=("Consolas", 12)).pack(anchor='w', pady=(0,10))
        
        # Canvas para scroll si hay muchos personajes (opcional, por ahora frame simple)
        self.grid_chars = tk.Frame(self.stories_content, bg="black")
        self.grid_chars.pack(fill='both', expand=True)
        
        threading.Thread(target=lambda: self.cargar_personajes_grid(query), daemon=True).start()

    def cargar_personajes_grid(self, query=""):
        try:
            res = requests.get(f"{SERVER_URL}/blitzo_characters", params={"perfil": self.usuario_activo}, timeout=5)
            if res.status_code == 200:
                chars = res.json()
                row, col = 0, 0
                max_cols = 4
                
                for char in chars:
                    if query and query not in char['nombre'].lower(): continue

                    # Tarjeta de personaje
                    card = tk.Frame(self.grid_chars, bg="#111", bd=0, highlightbackground=self.color_tema, highlightthickness=1, padx=10, pady=10)
                    card.grid(row=row, column=col, padx=10, pady=10, sticky="nsew")
                    card.bind("<Button-1>", lambda e, n=char['nombre']: self.ver_historias_personaje(n))
                    
                    # Botón Eliminar Personaje (X)
                    btn_del = tk.Button(card, text="X", bg="black", fg=self.color_tema, bd=0, font=("Arial", 8, "bold"),
                                        command=lambda c=char: self.borrar_personaje(c))
                    btn_del.place(relx=1.0, rely=0.0, anchor="ne", x=-2, y=2)

                    tk.Label(card, text=char['nombre'].upper(), fg=self.color_secundario, bg="#111", font=("Consolas", 11, "bold")).pack(anchor='center')
                    
                    desc = char.get('descripcion', '')
                    if len(desc) > 40: desc = desc[:37] + "..."
                    lbl_desc = tk.Label(card, text=desc, fg="#888", bg="#111", font=("Arial", 9), wraplength=150, justify='left')
                    lbl_desc.pack(anchor='w', pady=5)
                    
                    # Propagar el evento de click a los hijos para que funcione al dar click en el texto
                    for child in card.winfo_children():
                        child.bind("<Button-1>", lambda e, n=char['nombre']: self.ver_historias_personaje(n))
                    
                    col += 1
                    if col >= max_cols:
                        col = 0
                        row += 1
        except Exception as e:
            print(f"Error cargando personajes: {e}")

    def mostrar_confirmacion_interna(self, titulo, mensaje, comando_si):
        """ Muestra una confirmación superpuesta en el contenedor principal """
        overlay = tk.Frame(self.main_container, bg="black")
        overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        
        box = tk.Frame(overlay, bg="#111", bd=2, relief="solid", highlightbackground=self.color_tema, highlightthickness=1)
        box.place(relx=0.5, rely=0.5, anchor="center", width=400, height=200)
        
        tk.Label(box, text=titulo, fg=self.color_tema, bg="#111", font=("Consolas", 14, "bold")).pack(pady=(20, 10))
        tk.Label(box, text=mensaje, fg="white", bg="#111", font=("Arial", 10), wraplength=350).pack(pady=10)
        
        btn_frame = tk.Frame(box, bg="#111")
        btn_frame.pack(pady=20)
        
        def confirmar():
            comando_si()
            overlay.destroy()
            
        tk.Button(btn_frame, text=" CONFIRMAR ", bg="#440000", fg="red", font=("Consolas", 10, "bold"),
                  bd=0, padx=15, pady=5, cursor="hand2",
                  command=confirmar).pack(side='left', padx=10)
        
        tk.Button(btn_frame, text=" CANCELAR ", bg="#222", fg="white", font=("Consolas", 10),
                  bd=0, padx=15, pady=5, cursor="hand2",
                  command=overlay.destroy).pack(side='right', padx=10)

    def borrar_personaje(self, char):
        def enviar():
            try:
                requests.post(f"{SERVER_URL}/blitzo_characters/delete", json={"id": char['id'], "perfil": self.usuario_activo})
                self.window.after(0, self.vista_home_historias)
            except: pass
            
        self.mostrar_confirmacion_interna(
            "ELIMINAR PERSONAJE", 
            f"¿Estás seguro de borrar a {char['nombre']}? Se perderán sus datos.", 
            lambda: threading.Thread(target=enviar, daemon=True).start()
        )

    def ver_historias_personaje(self, nombre_pj, query=""):
        """ Muestra lista de historias donde aparece el personaje """
        self.current_stories_view = 'stories'
        self.current_char_view = nombre_pj

        for w in self.stories_content.winfo_children(): w.destroy()
        
        header = tk.Frame(self.stories_content, bg="black")
        header.pack(fill='x', pady=10)
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=self.vista_home_historias).pack(side='left')
        tk.Label(header, text=f"HISTORIAS CON: {nombre_pj.upper()}", fg=self.color_secundario, bg="black", font=("Consolas", 12, "bold")).pack(side='left', padx=20)
        
        list_frame = tk.Frame(self.stories_content, bg="black")
        list_frame.pack(fill='both', expand=True, padx=20)
        
        def cargar():
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_stories", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    historias = res.json()
                    encontradas = [h for h in historias if nombre_pj in h.get('personajes', [])]
                    if query:
                        encontradas = [h for h in encontradas if query in h['nombre'].lower()]
                    
                    if not encontradas:
                        tk.Label(list_frame, text="Este personaje aún no ha participado en ninguna aventura.", fg="#666", bg="black").pack(pady=20)
                    
                    for h in encontradas:
                        row = tk.Frame(list_frame, bg="#111")
                        row.pack(fill='x', pady=2)
                        
                        btn = tk.Button(row, text=f"📖 {h['nombre']} ", bg="#111", fg="white", 
                                        font=("Consolas", 11), anchor='w', padx=10, pady=5, bd=0, activebackground="#222", activeforeground="white",
                                        command=lambda x=h['id'], y=h['nombre']: self.vista_chat_historia(x, y))
                        btn.pack(side='left', fill='both', expand=True)
                        
                        btn_del = tk.Button(row, text=" X ", bg="black", fg=self.color_tema, bd=0, font=("Arial", 9, "bold"),
                                            command=lambda s=h: self.borrar_historia(s, nombre_pj))
                        btn_del.pack(side='right', fill='y')
            except: pass
        threading.Thread(target=cargar, daemon=True).start()

    def borrar_historia(self, story, nombre_pj):
        def enviar():
            try:
                requests.post(f"{SERVER_URL}/blitzo_stories/delete", json={"id": story['id'], "perfil": self.usuario_activo})
                self.window.after(0, lambda: self.ver_historias_personaje(nombre_pj))
            except: pass

        self.mostrar_confirmacion_interna(
            "ELIMINAR HISTORIA", 
            f"¿Borrar la historia '{story['nombre']}'?", 
            lambda: threading.Thread(target=enviar, daemon=True).start()
        )

    def vista_crear_personaje(self):
        """ Formulario para añadir personaje """
        for w in self.stories_content.winfo_children(): w.destroy()
        
        tk.Label(self.stories_content, text="CREAR NUEVO PERSONAJE", fg=self.color_secundario, bg="black", font=("Consolas", 14, "bold")).pack(pady=10)
        
        tk.Label(self.stories_content, text="NOMBRE:", fg="white", bg="black", font=("Consolas", 10)).pack(anchor='w')
        self.ent_char_name = tk.Entry(self.stories_content, bg="#222", fg="white", insertbackground="white", font=("Consolas", 12), bd=0)
        self.ent_char_name.pack(fill='x', pady=5, ipady=5)
        
        tk.Label(self.stories_content, text="DESCRIPCIÓN:", fg="white", bg="black", font=("Consolas", 10)).pack(anchor='w', pady=(10,0))
        self.txt_char_desc = tk.Text(self.stories_content, height=5, bg="#222", fg="white", insertbackground="white", font=("Consolas", 11), bd=0, padx=5, pady=5)
        self.txt_char_desc.pack(fill='x', pady=5)
        
        btn_save = tk.Button(self.stories_content, text=" GUARDAR DATOS ", bg=self.color_secundario, fg="black", font=("Consolas", 11, "bold"), command=self.guardar_personaje)
        btn_save.pack(pady=20, fill='x')
        
        btn_back = tk.Button(self.stories_content, text=" CANCELAR ", bg="#333", fg="white", bd=0, command=self.vista_home_historias)
        btn_back.pack()

    def guardar_personaje(self):
        nombre = self.ent_char_name.get().strip()
        desc = self.txt_char_desc.get("1.0", "end").strip()
        if not nombre: return
        
        def enviar():
            try:
                payload = {"nombre": nombre, "descripcion": desc, "perfil": self.usuario_activo}
                requests.post(f"{SERVER_URL}/blitzo_characters", json=payload, timeout=5)
                # Volver al home en el hilo principal
                self.window.after(0, self.vista_home_historias)
            except Exception as e: print(f"Error guardando pj: {e}")
        threading.Thread(target=enviar, daemon=True).start()

    def vista_nueva_historia(self):
        """ Formulario para crear nueva historia """
        for w in self.stories_content.winfo_children(): w.destroy()
        
        # --- FOOTER (Botones y Contexto) - Se empaquetan primero al fondo para asegurar visibilidad ---
        btn_back = tk.Button(self.stories_content, text=" CANCELAR ", bg="#333", fg="white", bd=0, command=self.vista_home_historias)
        btn_back.pack(side='bottom', fill='x', pady=(0, 10))

        btn_create = tk.Button(self.stories_content, text=" INICIAR HISTORIA ", bg=self.color_tema, fg="black", font=("Consolas", 11, "bold"), command=self.crear_historia)
        btn_create.pack(side='bottom', fill='x', pady=(10, 10))

        # Contexto justo encima de los botones
        self.combo_contexto = ttk.Combobox(self.stories_content, state="readonly", font=("Consolas", 10))
        self.combo_contexto.pack(side='bottom', fill='x', pady=5)
        
        tk.Label(self.stories_content, text="CONTEXTO PREVIO (OPCIONAL):", fg="#888", bg="black", font=("Consolas", 9)).pack(side='bottom', anchor='w', pady=(10,0))

        self.historias_disponibles = []
        threading.Thread(target=self.cargar_historias_para_contexto, daemon=True).start()

        # --- HEADER (Título y Nombre) ---
        tk.Label(self.stories_content, text="NUEVA AVENTURA", fg=self.color_tema, bg="black", font=("Consolas", 14, "bold")).pack(side='top', pady=10)
        
        tk.Label(self.stories_content, text="TÍTULO DE LA HISTORIA:", fg="white", bg="black", font=("Consolas", 10)).pack(side='top', anchor='w')
        self.ent_story_name = tk.Entry(self.stories_content, bg="#222", fg="white", insertbackground="white", font=("Consolas", 12), bd=0)
        self.ent_story_name.pack(side='top', fill='x', pady=5, ipady=5)
        
        tk.Label(self.stories_content, text="PERSONAJES PARTICIPANTES:", fg="white", bg="black", font=("Consolas", 10)).pack(side='top', anchor='w', pady=(10,0))
        
        # --- BODY (Lista de personajes - Expansible) ---
        self.frame_chars_select = tk.Frame(self.stories_content, bg="#111", bd=1, relief="solid")
        self.frame_chars_select.pack(side='top', fill='both', expand=True, pady=5)
        
        # Canvas para scroll si hay muchos
        canvas = tk.Canvas(self.frame_chars_select, bg="#111", highlightthickness=0)
        scrollbar = tk.Scrollbar(self.frame_chars_select, orient="vertical", command=canvas.yview)
        self.scroll_frame_chars = tk.Frame(canvas, bg="#111")
        
        self.scroll_frame_chars.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.scroll_frame_chars, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        self.check_vars_chars = {} 
        self.map_id_nombre = {}
        
        threading.Thread(target=self.cargar_personajes_para_seleccion, daemon=True).start()

    def cargar_personajes_para_seleccion(self):
        try:
            res = requests.get(f"{SERVER_URL}/blitzo_characters", params={"perfil": self.usuario_activo}, timeout=5)
            if res.status_code == 200:
                chars = res.json()
                for char in chars:
                    self.map_id_nombre[char['id']] = char['nombre']
                    var = tk.BooleanVar()
                    chk = tk.Checkbutton(self.scroll_frame_chars, text=char['nombre'], variable=var, 
                                         bg="#111", fg="white", selectcolor=self.color_tema, activebackground="#222", 
                                         activeforeground="white", font=("Consolas", 10), anchor='w')
                    chk.pack(fill='x', padx=5, pady=2)
                    self.check_vars_chars[char['id']] = var
        except: pass

    def cargar_historias_para_contexto(self):
        try:
            res = requests.get(f"{SERVER_URL}/blitzo_stories", params={"perfil": self.usuario_activo}, timeout=5)
            if res.status_code == 200:
                self.historias_disponibles = res.json()
                nombres = [h['nombre'] for h in self.historias_disponibles]
                self.combo_contexto['values'] = ["Ninguno"] + nombres
                self.combo_contexto.current(0)
        except: 
            self.combo_contexto['values'] = ["Ninguno"]
            self.combo_contexto.current(0)

    def crear_historia(self):
        nombre = self.ent_story_name.get().strip()
        if not nombre: return
        
        selected_chars = [self.map_id_nombre[pid] for pid, var in self.check_vars_chars.items() if var.get()]
        
        contexto_nombre = self.combo_contexto.get()
        contexto_id = next((h['id'] for h in self.historias_disponibles if h['nombre'] == contexto_nombre), None)
        
        def enviar():
            try:
                payload = {"nombre": nombre, "personajes": selected_chars, "contexto_id": contexto_id, "perfil": self.usuario_activo}
                res = requests.post(f"{SERVER_URL}/blitzo_stories", json=payload, timeout=5)
                if res.status_code == 200:
                    data = res.json()
                    # Redirigir directamente al chat de la nueva historia
                    self.window.after(0, lambda: self.vista_chat_historia(data["id"], nombre))
            except Exception as e: print(f"Error creando historia: {e}")
        threading.Thread(target=enviar, daemon=True).start()

    def setup_lists_tab(self):
        # Limpiar la pestaña para evitar duplicados y superposiciones
        for w in self.tab_lists.winfo_children(): w.destroy()

        # --- BARRA SUPERIOR ---
        top_frame = tk.Frame(self.tab_lists, bg="black", pady=10)
        top_frame.pack(fill='x', padx=20)
        
        btn_new = tk.Button(top_frame, text=" + NUEVA LISTA ", bg="#222", fg=self.color_tema, 
                            font=("Consolas", 11, "bold"), bd=1, relief="flat", 
                            command=self.vista_crear_lista)
        btn_new.pack(side='left')
        
        # --- CONTENEDOR DE LISTAS ---
        self.lists_container = tk.Frame(self.tab_lists, bg="black")
        self.lists_container.pack(fill='both', expand=True, padx=20, pady=10)
        
        # Canvas para scroll vertical de las listas
        self.canvas_lists = tk.Canvas(self.lists_container, bg="black", highlightthickness=0)
        self.scroll_frame_lists = tk.Frame(self.canvas_lists, bg="black")
        
        self.scroll_frame_lists.bind("<Configure>", lambda e: self.canvas_lists.configure(scrollregion=self.canvas_lists.bbox("all")))
        
        # Crear la ventana dentro del canvas y guardarla para poder reconfigurar su ancho
        self.canvas_window = self.canvas_lists.create_window((0, 0), window=self.scroll_frame_lists, anchor="nw")
        
        self.canvas_lists.pack(side="left", fill="both", expand=True)
        
        # Ajustar ancho del frame interno al cambiar tamaño de ventana
        self.canvas_lists.bind("<Configure>", lambda e: self.canvas_lists.itemconfig(self.canvas_window, width=e.width))
        
        # --- SCROLL MÁGICO (Sin barra visible) ---
        def _on_mousewheel(event):
            self.canvas_lists.yview_scroll(int(-1*(event.delta/120)), "units")
        
        self.lists_container.bind("<MouseWheel>", _on_mousewheel)
        self.canvas_lists.bind("<MouseWheel>", _on_mousewheel)
        self.scroll_frame_lists.bind("<MouseWheel>", _on_mousewheel)
        
        self.cargar_listas()

    def vista_crear_lista(self):
        """ Muestra el formulario para crear una lista con múltiples items. """
        # Limpiar toda la pestaña para vista exclusiva (Estilo Historias)
        for w in self.tab_lists.winfo_children(): w.destroy()
        
        form_frame = tk.Frame(self.tab_lists, bg="black")
        form_frame.pack(fill='both', expand=True, padx=20, pady=10)
        
        tk.Label(form_frame, text="CREAR NUEVA LISTA", fg=self.color_tema, bg="black", font=("Consolas", 14, "bold")).pack(pady=10)
        
        tk.Label(form_frame, text="TÍTULO DE LA LISTA:", fg="white", bg="black", font=("Consolas", 10)).pack(anchor='w')
        ent_titulo = tk.Entry(form_frame, bg="#222", fg="white", insertbackground="white", font=("Consolas", 12), bd=0)
        ent_titulo.pack(fill='x', pady=5, ipady=5)
        
        tk.Label(form_frame, text="ELEMENTOS:", fg="white", bg="black", font=("Consolas", 10)).pack(anchor='w', pady=(10,0))
        
        items_frame = tk.Frame(form_frame, bg="black")
        items_frame.pack(fill='x', pady=5)
        
        self.entries_items = []
        
        def remove_row(row, ent):
            if ent in self.entries_items:
                self.entries_items.remove(ent)
            row.destroy()

        def add_entry_row():
            row = tk.Frame(items_frame, bg="black", pady=2)
            row.pack(fill='x')
            tk.Label(row, text="• ", fg=self.color_secundario, bg="black").pack(side='left')
            ent = tk.Entry(row, bg="#1a1a1a", fg="white", insertbackground="white", font=("Consolas", 11), bd=0)
            ent.pack(side='left', fill='x', expand=True, ipady=3)
            
            tk.Button(row, text=" X ", bg="#330000", fg="red", bd=0, font=("Arial", 8, "bold"),
                      command=lambda: remove_row(row, ent)).pack(side='right', padx=5)

            self.entries_items.append(ent)
            ent.focus_force()

        add_entry_row(); add_entry_row()
        
        btn_add_row = tk.Button(form_frame, text=" + AGREGAR OTRO ITEM ", bg="#333", fg="white", bd=0, command=add_entry_row)
        btn_add_row.pack(anchor='w', pady=5)
        
        def guardar():
            titulo = ent_titulo.get().strip()
            if not titulo: return
            items = [e.get().strip() for e in self.entries_items if e.get().strip()]
            
            payload = {"titulo": titulo, "items": items, "perfil": self.usuario_activo}
            requests.post(f"{SERVER_URL}/blitzo_lists", json=payload)
            self.setup_lists_tab()
            
        tk.Button(form_frame, text=" GUARDAR LISTA ", bg=self.color_tema, fg="black", font=("Arial", 10, "bold"), command=guardar).pack(fill='x', pady=20)
        tk.Button(form_frame, text=" CANCELAR ", bg="#222", fg="white", bd=0, command=self.setup_lists_tab).pack(fill='x')

    def cargar_listas(self):
        for w in self.scroll_frame_lists.winfo_children(): w.destroy()
        
        def _cargar():
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_lists", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    listas = res.json()
                    for l in listas:
                        self.window.after(0, lambda x=l: self._render_lista_card(x))
            except: pass
        threading.Thread(target=_cargar, daemon=True).start()

    def _render_lista_card(self, lista_data):
        card = tk.Frame(self.scroll_frame_lists, bg="#111", bd=1, relief="solid", pady=5, padx=5)
        card.pack(fill='x', pady=10, padx=5)
        
        header = tk.Frame(card, bg="#111")
        header.pack(fill='x')
        tk.Label(header, text=lista_data['titulo'].upper(), fg=self.color_secundario, bg="#111", font=("Consolas", 12, "bold")).pack(side='left')
        tk.Button(header, text=" BORRAR LISTA ", bg="#330000", fg="red", bd=0, font=("Arial", 8), command=lambda: self.accion_lista('delete_list', lista_data['id'])).pack(side='right')

        for item in lista_data.get('items', []):
            row = tk.Frame(card, bg="#111")
            row.pack(fill='x', pady=1)
            var = tk.BooleanVar(value=item['completado'])
            chk = tk.Checkbutton(row, variable=var, bg="#111", activebackground="#111", selectcolor="#333", command=lambda i=item['id']: self.accion_lista('toggle', lista_data['id'], item_id=i))
            chk.pack(side='left')
            fg = "#666" if item['completado'] else "white"
            font_s = ("Arial", 10, "overstrike") if item['completado'] else ("Arial", 10)
            tk.Label(row, text=item['texto'], fg=fg, bg="#111", font=font_s, anchor='w').pack(side='left', fill='x', expand=True)
            tk.Button(row, text="x", bg="#111", fg="#555", bd=0, font=("Arial", 8), command=lambda i=item['id']: self.accion_lista('delete_item', lista_data['id'], item_id=i)).pack(side='right')

        add_frame = tk.Frame(card, bg="#111", pady=5)
        add_frame.pack(fill='x', pady=(5,0))
        ent_new = tk.Entry(add_frame, bg="#222", fg="white", insertbackground="white", bd=0)
        ent_new.pack(side='left', fill='x', expand=True)
        def quick_add(event=None):
            if txt := ent_new.get().strip(): self.accion_lista('add_item', lista_data['id'], texto=txt)
        ent_new.bind("<Return>", quick_add)
        tk.Button(add_frame, text="+", bg="#333", fg="white", bd=0, command=quick_add).pack(side='right', padx=2)

        # Vincular scroll a todos los elementos de la tarjeta
        def _on_mousewheel(event):
            self.canvas_lists.yview_scroll(int(-1*(event.delta/120)), "units")
        def bind_recursive(w):
            w.bind("<MouseWheel>", _on_mousewheel)
            for child in w.winfo_children(): bind_recursive(child)
        bind_recursive(card)

    def accion_lista(self, accion, list_id, item_id=None, texto=None):
        def enviar():
            payload = {"accion": accion, "list_id": list_id, "perfil": self.usuario_activo}
            if item_id: payload["item_id"] = item_id
            if texto: payload["texto"] = texto
            requests.post(f"{SERVER_URL}/blitzo_lists/actions", json=payload)
            self.window.after(0, self.cargar_listas)
        threading.Thread(target=enviar, daemon=True).start()

    def setup_extras_tab(self):
        for w in self.tab_extras.winfo_children(): w.destroy()

        # Restaurar bloqueo de flechas en el notebook (para que no cambie de pestaña)
        # Y limpiar bindings globales de la ventana para que no interfieran fuera de los juegos
        for key in ["<Left>", "<Right>", "<Up>", "<Down>", "a", "A", "s", "S", "d", "D", "w", "W", "<space>"]:
            self.window.unbind(key)
        
        for key in ["<Left>", "<Right>", "<Up>", "<Down>"]:
            self.notebook.bind(key, lambda e: "break")
            
        self.snake_running = False
        self.tetris_running = False
        self.si_running = False

        tk.Label(self.tab_extras, text="ZONA DE EXTRAS", fg=self.color_tema, bg="black", font=("Consolas", 14, "bold")).pack(pady=20)

        # Menú de selección (Cuadritos)
        frame_menu = tk.Frame(self.tab_extras, bg="black")
        frame_menu.pack(expand=True)

        # Lista de herramientas en orden
        items = [
            {"text": "DIBUJO\n(LIBRE)", "cmd": lambda: self.abrir_paint("LIBRE")},
            {"text": "RULETA\n(SUERTE)", "cmd": self.abrir_ruleta},
            {"text": "SECUENCIAS\n(MACROS)", "cmd": self.abrir_secuencias},
            {"text": "DRIVE\n(NUBE)", "cmd": self.abrir_drive},
            {"text": "TEMPORIZADOR", "cmd": self.abrir_temporizador},
            {"text": "ALARMA", "cmd": self.abrir_alarma},
            {"text": "CRONÓMETRO", "cmd": self.abrir_cronometro},
            {"text": "TETRIS", "cmd": self.abrir_tetris},
            {"text": "SNAKE", "cmd": self.abrir_snake},
            {"text": "SPACE\nINVADERS", "cmd": self.abrir_space_invaders},
            {"text": "HÁBITOS", "cmd": self.abrir_habitos},
        ]

        max_cols = 4
        # Dividir items en filas para centrado dinámico
        rows = [items[i:i + max_cols] for i in range(0, len(items), max_cols)]

        for row_items in rows:
            row_frame = tk.Frame(frame_menu, bg="black")
            row_frame.pack(pady=20)
            
            for item_data in row_items:
                f_wrap = tk.Frame(row_frame, bg=self.color_secundario, padx=1, pady=1)
                f_wrap.pack(side="left", padx=20)
                
                tk.Button(f_wrap, text=item_data["text"], bg="#222", fg=self.color_secundario,
                          font=("Consolas", 12, "bold"), width=20, height=5, bd=0, relief="flat", 
                          highlightthickness=0, takefocus=0,
                          command=item_data["cmd"]).pack()

    def _crear_header_extras(self, titulo):
        header = tk.Frame(self.tab_extras, bg="black")
        header.pack(fill="x", pady=10, padx=20)
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=self.setup_extras_tab).pack(side="left")
        tk.Label(header, text=titulo, fg=self.color_tema, bg="black", font=("Consolas", 12, "bold")).pack(side="left", padx=20)

    # --- TEMPORIZADOR ---
    def abrir_temporizador(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        self._crear_header_extras("TEMPORIZADOR")
        
        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(expand=True)
        
        self.lbl_timer = tk.Label(content, text="00:00:00", font=("Consolas", 48, "bold"), fg=self.color_secundario, bg="black")
        self.lbl_timer.pack(pady=20)
        
        frame_inputs = tk.Frame(content, bg="black")
        frame_inputs.pack(pady=10)
        
        self.ent_h = self._crear_input_tiempo(frame_inputs, "H", limit=100)
        self.ent_m = self._crear_input_tiempo(frame_inputs, "M", limit=60)
        self.ent_s = self._crear_input_tiempo(frame_inputs, "S", limit=60)
        
        frame_btns = tk.Frame(content, bg="black")
        frame_btns.pack(pady=20)
        
        tk.Button(frame_btns, text="INICIAR", bg="#004400", fg="lime", font=("Arial", 12, "bold"), command=self.iniciar_timer).pack(side="left", padx=10)
        tk.Button(frame_btns, text="DETENER", bg="#440000", fg="red", font=("Arial", 12, "bold"), command=self.detener_timer).pack(side="left", padx=10)
        
        self.timer_running = False
        self.timer_seconds = 0

    def _crear_input_tiempo(self, parent, label, limit=60):
        f = tk.Frame(parent, bg="black")
        f.pack(side="left", padx=5)
        tk.Label(f, text=label, fg="white", bg="black").pack()
        e = tk.Entry(f, width=3, font=("Consolas", 14), bg="#222", fg="white", justify="center")
        e.insert(0, "00")
        e.pack()

        def _ajustar(delta):
            try:
                val = int(e.get())
            except:
                val = 0
            
            nuevo = val + delta
            if nuevo < 0: nuevo = limit - 1
            if nuevo >= limit: nuevo = 0
            
            e.delete(0, tk.END)
            e.insert(0, f"{nuevo:02}")
            return "break"

        e.bind("<MouseWheel>", lambda event: _ajustar(1 if event.delta > 0 else -1))
        e.bind("<Up>", lambda event: _ajustar(1))
        e.bind("<Down>", lambda event: _ajustar(-1))

        return e

    def iniciar_timer(self):
        if self.timer_running: return
        try:
            h = int(self.ent_h.get())
            m = int(self.ent_m.get())
            s = int(self.ent_s.get())
            self.timer_seconds = h*3600 + m*60 + s
            if self.timer_seconds > 0:
                self.timer_running = True
                self.actualizar_timer()
        except: pass

    def detener_timer(self):
        self.timer_running = False

    def actualizar_timer(self):
        if self.timer_running and self.timer_seconds > 0:
            self.timer_seconds -= 1
            m, s = divmod(self.timer_seconds, 60)
            h, m = divmod(m, 60)
            self.lbl_timer.config(text=f"{h:02}:{m:02}:{s:02}")
            if self.timer_seconds == 0:
                self.timer_running = False
                self.disparar_alerta_sonora("Tiempo finalizado.")
                messagebox.showinfo("Temporizador", "¡Tiempo terminado!")
            else:
                self.window.after(1000, self.actualizar_timer)

    # --- ALARMA ---
    def abrir_alarma(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        self._crear_header_extras("ALARMA")
        
        self.alarm_content = tk.Frame(self.tab_extras, bg="black")
        self.alarm_content.pack(fill="both", expand=True, padx=20)
        
        self.mostrar_lista_alarmas()

    def mostrar_lista_alarmas(self):
        for w in self.alarm_content.winfo_children(): w.destroy()
        
        tk.Button(self.alarm_content, text="+ NUEVA ALARMA", bg=self.color_tema, fg="black", 
                  font=("Consolas", 12, "bold"), command=lambda: self.vista_crear_alarma(None)).pack(fill="x", pady=10)
        
        self.frame_lista_alarmas = tk.Frame(self.alarm_content, bg="black")
        self.frame_lista_alarmas.pack(fill="both", expand=True)
        
        self.cargar_alarmas_ui()

    def vista_crear_alarma(self, idx=None):
        for w in self.alarm_content.winfo_children(): w.destroy()
        self.alarm_editing_idx = idx
        
        titulo = "EDITAR ALARMA" if idx is not None else "CONFIGURAR ALARMA"
        tk.Label(self.alarm_content, text=titulo, fg="white", bg="black", font=("Consolas", 14)).pack(pady=10)
        
        frame_time = tk.Frame(self.alarm_content, bg="black")
        frame_time.pack(pady=10)
        
        self.ent_alarm_h = self._crear_input_tiempo(frame_time, "HORA", limit=24)
        self.ent_alarm_m = self._crear_input_tiempo(frame_time, "MINUTO", limit=60)
        
        # Valores por defecto
        h_val, m_val = "00", "00"
        days_val = [0, 1, 2, 3, 4, 5, 6]
        one_time_val = False

        if idx is not None and hasattr(self, 'alarmas_activas') and 0 <= idx < len(self.alarmas_activas):
            alarm = self.alarmas_activas[idx]
            if isinstance(alarm, dict):
                try:
                    h_val, m_val = alarm["time"].split(":")
                    days_val = alarm["days"]
                    one_time_val = alarm.get("one_time", False)
                except: pass
        
        # Cargar valores en inputs
        self.ent_alarm_h.delete(0, tk.END); self.ent_alarm_h.insert(0, h_val)
        self.ent_alarm_m.delete(0, tk.END); self.ent_alarm_m.insert(0, m_val)

        self.var_one_time = tk.BooleanVar(value=one_time_val)
        tk.Checkbutton(self.alarm_content, text="Sonar solo una vez (No repetir)", variable=self.var_one_time, 
                       bg="black", fg="white", selectcolor=self.color_tema, 
                       activebackground="black", activeforeground="white").pack(pady=5)

        tk.Label(self.alarm_content, text="DÍAS:", fg="white", bg="black").pack(pady=(10, 5))
        frame_days = tk.Frame(self.alarm_content, bg="black")
        frame_days.pack()
        
        dias = ["L", "M", "X", "J", "V", "S", "D"]
        self.vars_dias = []
        for i, d in enumerate(dias):
            var = tk.BooleanVar(value=(i in days_val))
            self.vars_dias.append(var)
            tk.Checkbutton(frame_days, text=d, variable=var, bg="black", fg="white", 
                           selectcolor=self.color_tema, activebackground="black", activeforeground="white").pack(side="left", padx=5)
                           
        frame_btns = tk.Frame(self.alarm_content, bg="black")
        frame_btns.pack(pady=20, fill="x")
        
        tk.Button(frame_btns, text="GUARDAR", bg=self.color_tema, fg="black", font=("Arial", 10, "bold"),
                  command=self.guardar_nueva_alarma).pack(side="left", fill="x", expand=True, padx=5)
        tk.Button(frame_btns, text="CANCELAR", bg="#333", fg="white", font=("Arial", 10),
                  command=self.mostrar_lista_alarmas).pack(side="right", fill="x", expand=True, padx=5)

    def guardar_nueva_alarma(self):
        try:
            h = int(self.ent_alarm_h.get())
            m = int(self.ent_alarm_m.get())
            time_str = f"{h:02}:{m:02}"
            
            days_selected = [i for i, var in enumerate(self.vars_dias) if var.get()]
            
            if not hasattr(self, 'alarmas_activas'): self.alarmas_activas = []
            
            nueva_alarma = {
                "time": time_str,
                "days": days_selected,
                "active": True,
                "one_time": self.var_one_time.get()
            }
            
            if hasattr(self, 'alarm_editing_idx') and self.alarm_editing_idx is not None:
                self.alarmas_activas[self.alarm_editing_idx] = nueva_alarma
                self.alarm_editing_idx = None
            else:
                self.alarmas_activas.append(nueva_alarma)
            
            if not hasattr(self, 'alarm_checker_running') or not self.alarm_checker_running:
                self.iniciar_checker_alarmas()
                
            self.mostrar_lista_alarmas()
        except: pass

    def cargar_alarmas_ui(self):
        for w in self.frame_lista_alarmas.winfo_children(): w.destroy()
        
        if not hasattr(self, 'alarmas_activas') or not self.alarmas_activas:
            tk.Label(self.frame_lista_alarmas, text="No hay alarmas activas.", fg="#666", bg="black").pack(pady=20)
            return

        dias_str = ["L", "M", "X", "J", "V", "S", "D"]

        for i, alarm in enumerate(self.alarmas_activas):
            if isinstance(alarm, str):
                alarm = {"time": alarm, "days": [0,1,2,3,4,5,6], "active": True, "one_time": False}
                self.alarmas_activas[i] = alarm
            
            row = tk.Frame(self.frame_lista_alarmas, bg="#111", pady=5, padx=5)
            row.pack(fill="x", pady=2)
            
            tk.Label(row, text=alarm["time"], fg="white", bg="#111", font=("Consolas", 14, "bold")).pack(side="left", padx=10)
            
            if alarm.get("one_time"):
                days_text = "Una sola vez"
            else:
                days_text = "Todos los días" if len(alarm["days"]) == 7 else " ".join([dias_str[d] for d in alarm["days"]]) if alarm["days"] else "Desactivada"
            
            tk.Label(row, text=days_text, fg="#888", bg="#111", font=("Arial", 9)).pack(side="left", padx=10)
            
            tk.Button(row, text="X", bg="#330000", fg="red", bd=0, font=("Arial", 8, "bold"),
                      command=lambda idx=i: self.borrar_alarma_idx(idx)).pack(side="right", padx=5)
            
            tk.Button(row, text="✏", bg="#333", fg=self.color_secundario, bd=0, font=("Arial", 8, "bold"),
                      command=lambda idx=i: self.vista_crear_alarma(idx)).pack(side="right", padx=5)

    def borrar_alarma_idx(self, idx):
        if 0 <= idx < len(self.alarmas_activas):
            del self.alarmas_activas[idx]
            self.cargar_alarmas_ui()

    def iniciar_checker_alarmas(self):
        self.alarm_checker_running = True
        def check():
            last_minute_checked = None
            while self.alarm_checker_running:
                now = datetime.now()
                current_time = now.strftime("%H:%M")
                current_day = now.weekday()
                
                if current_time != last_minute_checked:
                    if hasattr(self, 'alarmas_activas'):
                        for alarm in self.alarmas_activas:
                            if isinstance(alarm, str):
                                if alarm == current_time:
                                    self.disparar_alerta_sonora(f"Es la hora: {current_time}")
                                    messagebox.showinfo("Alarma", f"¡Es la hora {current_time}!")
                            elif isinstance(alarm, dict):
                                if alarm["active"] and alarm["time"] == current_time:
                                    should_ring = False
                                    if alarm.get("one_time", False):
                                        should_ring = True
                                        alarm["active"] = False # Desactivar tras sonar
                                        # Opcional: Actualizar UI si está visible
                                    elif current_day in alarm["days"]:
                                        should_ring = True
                                    
                                    if should_ring:
                                        self.disparar_alerta_sonora(f"Es la hora: {current_time}")
                                        messagebox.showinfo("Alarma", f"¡Es la hora {current_time}!")
                    last_minute_checked = current_time
                time.sleep(1)
        threading.Thread(target=check, daemon=True).start()

    def disparar_alerta_sonora(self, mensaje_fallback):
        """ Reproduce el archivo custom o la voz por defecto """
        if hasattr(self, 'custom_alarm_path') and self.custom_alarm_path and os.path.exists(self.custom_alarm_path):
            try:
                # Detener música actual si suena
                if self.is_playing:
                    pygame.mixer.music.stop()
                
                pygame.mixer.music.load(self.custom_alarm_path)
                pygame.mixer.music.play()
            except:
                self.visor.reproducir_respuesta(mensaje_fallback)
        else:
            self.visor.reproducir_respuesta(mensaje_fallback)

    # --- CRONÓMETRO ---
    def abrir_cronometro(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        self._crear_header_extras("CRONÓMETRO")
        
        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(expand=True)
        
        self.lbl_chrono = tk.Label(content, text="00:00:00.00", font=("Consolas", 48, "bold"), fg=self.color_secundario, bg="black")
        self.lbl_chrono.pack(pady=20)
        
        frame_btns = tk.Frame(content, bg="black")
        frame_btns.pack(pady=20)
        
        tk.Button(frame_btns, text="INICIAR", bg="#004400", fg="lime", font=("Arial", 12, "bold"), width=10, command=self.iniciar_chrono).pack(side="left", padx=5)
        tk.Button(frame_btns, text="PAUSAR", bg="#444400", fg="yellow", font=("Arial", 12, "bold"), width=10, command=self.pausar_chrono).pack(side="left", padx=5)
        tk.Button(frame_btns, text="REINICIAR", bg="#440000", fg="red", font=("Arial", 12, "bold"), width=10, command=self.reset_chrono).pack(side="left", padx=5)
        
        self.chrono_running = False
        self.chrono_start_time = None
        self.chrono_elapsed = 0

    def iniciar_chrono(self):
        if not self.chrono_running:
            self.chrono_running = True
            self.chrono_start_time = time.time() - self.chrono_elapsed
            self.actualizar_chrono()

    def pausar_chrono(self):
        if self.chrono_running:
            self.chrono_running = False
            self.chrono_elapsed = time.time() - self.chrono_start_time

    def reset_chrono(self):
        self.chrono_running = False
        self.chrono_elapsed = 0
        self.lbl_chrono.config(text="00:00:00.00")

    def actualizar_chrono(self):
        if self.chrono_running:
            elapsed = time.time() - self.chrono_start_time
            m, s = divmod(elapsed, 60)
            h, m = divmod(m, 60)
            ms = int((elapsed - int(elapsed)) * 100)
            self.lbl_chrono.config(text=f"{int(h):02}:{int(m):02}:{int(s):02}.{ms:02}")
            self.window.after(50, self.actualizar_chrono)

    # --- SNAKE ---
    def abrir_snake(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        self._crear_header_extras("SNAKE (SERPIENTE)")
        
        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(expand=True, fill="both", padx=20, pady=10)
        
        self.snake_cols = 20
        self.snake_rows = 20
        self.snake_cell_size = 20
        w = self.snake_cols * self.snake_cell_size
        h = self.snake_rows * self.snake_cell_size
        
        self.canvas_snake = tk.Canvas(content, width=w, height=h, bg="#111", highlightthickness=1, highlightbackground=self.color_tema)
        self.canvas_snake.pack(pady=10)
        
        self.lbl_snake_score = tk.Label(content, text="PUNTUACIÓN: 0", fg="white", bg="black", font=("Consolas", 12, "bold"))
        self.lbl_snake_score.pack()
        
        tk.Button(content, text=" INICIAR JUEGO ", bg=self.color_tema, fg="black", font=("Arial", 10, "bold"), command=self.iniciar_snake).pack(pady=10)
        tk.Label(content, text="Usa las flechas o WASD para moverte", fg="#666", bg="black").pack()
        
        # Usamos self.window para asegurar que las teclas se detecten siempre
        self.window.bind("<Left>", lambda e: [self.cambiar_dir_snake("Left"), "break"][1])
        self.window.bind("<Right>", lambda e: [self.cambiar_dir_snake("Right"), "break"][1])
        self.window.bind("<Up>", lambda e: [self.cambiar_dir_snake("Up"), "break"][1])
        self.window.bind("<Down>", lambda e: [self.cambiar_dir_snake("Down"), "break"][1])
        
        # Bindings WASD
        for k in ["a", "A"]: self.window.bind(k, lambda e: [self.cambiar_dir_snake("Left"), "break"][1])
        for k in ["d", "D"]: self.window.bind(k, lambda e: [self.cambiar_dir_snake("Right"), "break"][1])
        for k in ["w", "W"]: self.window.bind(k, lambda e: [self.cambiar_dir_snake("Up"), "break"][1])
        for k in ["s", "S"]: self.window.bind(k, lambda e: [self.cambiar_dir_snake("Down"), "break"][1])

    def iniciar_snake(self):
        if self.snake_running: return
        self.snake_running = True
        self.snake_body = [(5, 5), (4, 5), (3, 5)]
        self.snake_direction = "Right"
        self.snake_last_dir = "Right" # Evita el bug de giro de 180 grados
        self.snake_score = 0
        self.lbl_snake_score.config(text=f"PUNTUACIÓN: 0")
        self.generar_comida_snake()
        self.loop_snake()

    def generar_comida_snake(self):
        while True:
            x = random.randint(0, self.snake_cols - 1)
            y = random.randint(0, self.snake_rows - 1)
            if (x, y) not in self.snake_body:
                self.snake_food = (x, y)
                break

    def cambiar_dir_snake(self, new_dir):
        opposites = {"Left": "Right", "Right": "Left", "Up": "Down", "Down": "Up"}
        # Comparamos con la ÚLTIMA dirección ejecutada, no la actual (que puede haber cambiado en este frame)
        if new_dir != opposites.get(self.snake_last_dir):
            self.snake_direction = new_dir

    def loop_snake(self):
        if not self.snake_running: return
        head_x, head_y = self.snake_body[0]
        
        if self.snake_direction == "Left": head_x -= 1
        elif self.snake_direction == "Right": head_x += 1
        elif self.snake_direction == "Up": head_y -= 1
        elif self.snake_direction == "Down": head_y += 1
        
        if head_x < 0 or head_x >= self.snake_cols or head_y < 0 or head_y >= self.snake_rows or (head_x, head_y) in self.snake_body:
            self.snake_running = False
            self.canvas_snake.create_text(200, 200, text="GAME OVER", fill="red", font=("Arial", 24, "bold"))
            return
            
        self.snake_body.insert(0, (head_x, head_y))
        if (head_x, head_y) == self.snake_food:
            self.snake_score += 10
            self.lbl_snake_score.config(text=f"PUNTUACIÓN: {self.snake_score}")
            self.generar_comida_snake()
        else:
            self.snake_body.pop()
            
        self.canvas_snake.delete("all")
        fx, fy = self.snake_food
        self.canvas_snake.create_oval(fx*20, fy*20, (fx+1)*20, (fy+1)*20, fill="red")
        for x, y in self.snake_body:
            self.canvas_snake.create_rectangle(x*20, y*20, (x+1)*20, (y+1)*20, fill=self.color_tema, outline="black")
        
        self.snake_last_dir = self.snake_direction # Actualizamos la dirección ejecutada
        self.window.after(100, self.loop_snake)

    # --- TETRIS ---
    def abrir_tetris(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        self._crear_header_extras("TETRIS")
        
        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(expand=True, fill="both", padx=20, pady=10)
        
        # Layout horizontal (Juego | Panel)
        game_area = tk.Frame(content, bg="black")
        game_area.pack(expand=True)

        self.tetris_cols, self.tetris_rows, self.tetris_cell = 10, 20, 25
        self.canvas_tetris = tk.Canvas(game_area, width=self.tetris_cols*25, height=self.tetris_rows*25, bg="#111", highlightthickness=1, highlightbackground=self.color_tema)
        self.canvas_tetris.pack(side="left", padx=20)
        
        # Panel lateral de control
        side_panel = tk.Frame(game_area, bg="black")
        side_panel.pack(side="left", fill="y", padx=20)

        self.lbl_tetris_score = tk.Label(side_panel, text="PUNTUACIÓN: 0", fg="white", bg="black", font=("Consolas", 14, "bold"))
        self.lbl_tetris_score.pack(pady=20)
        
        tk.Button(side_panel, text=" INICIAR JUEGO ", bg=self.color_tema, fg="black", font=("Arial", 12, "bold"), width=15, command=self.iniciar_tetris).pack(pady=10)
        
        tk.Label(side_panel, text="CONTROLES (WASD):", fg=self.color_secundario, bg="black", font=("Arial", 10, "bold")).pack(pady=(20, 5))
        tk.Label(side_panel, text="W: Rotar\nA: Izquierda\nD: Derecha\nS: Bajar", fg="#888", bg="black", justify="left").pack()
        
        self.tetris_shapes = [[[1, 1, 1, 1]], [[1, 1], [1, 1]], [[0, 1, 0], [1, 1, 1]], [[1, 0, 0], [1, 1, 1]], [[0, 0, 1], [1, 1, 1]], [[0, 1, 1], [1, 1, 0]], [[1, 1, 0], [0, 1, 1]]]
        self.tetris_colors = ["cyan", "yellow", "purple", "orange", "blue", "green", "red"]
        
        # Bindings WASD
        for k in ["a", "A"]: self.window.bind(k, lambda e: [self.mover_tetris(-1, 0), "break"][1])
        for k in ["d", "D"]: self.window.bind(k, lambda e: [self.mover_tetris(1, 0), "break"][1])
        for k in ["s", "S"]: self.window.bind(k, lambda e: [self.mover_tetris(0, 1), "break"][1])
        for k in ["w", "W"]: self.window.bind(k, lambda e: [self.rotar_tetris(), "break"][1])

    def iniciar_tetris(self):
        if self.tetris_running: return
        self.tetris_running = True
        self.tetris_grid = [[0]*10 for _ in range(20)]
        self.tetris_score = 0
        self.lbl_tetris_score.config(text="PUNTUACIÓN: 0")
        self.spawn_tetris_piece()
        self.loop_tetris()

    def spawn_tetris_piece(self):
        idx = random.randint(0, 6)
        self.current_piece = {"shape": self.tetris_shapes[idx], "color": self.tetris_colors[idx], "x": 3, "y": 0}
        if self.check_collision(3, 0, self.current_piece["shape"]):
            self.tetris_running = False
            self.canvas_tetris.create_text(125, 250, text="GAME OVER", fill="red", font=("Arial", 20, "bold"))

    def check_collision(self, x, y, shape):
        for r, row in enumerate(shape):
            for c, val in enumerate(row):
                if val:
                    if x + c < 0 or x + c >= 10 or y + r >= 20: return True
                    if y + r >= 0 and self.tetris_grid[y + r][x + c]: return True
        return False

    def mover_tetris(self, dx, dy):
        if not self.tetris_running: return
        nx, ny = self.current_piece["x"] + dx, self.current_piece["y"] + dy
        if not self.check_collision(nx, ny, self.current_piece["shape"]):
            self.current_piece["x"], self.current_piece["y"] = nx, ny
            self.dibujar_tetris()
            return True
        return False

    def rotar_tetris(self):
        if not self.tetris_running: return
        new_shape = [list(row) for row in zip(*self.current_piece["shape"][::-1])]
        if not self.check_collision(self.current_piece["x"], self.current_piece["y"], new_shape):
            self.current_piece["shape"] = new_shape
            self.dibujar_tetris()

    def loop_tetris(self):
        if not self.tetris_running: return
        if not self.mover_tetris(0, 1):
            for r, row in enumerate(self.current_piece["shape"]):
                for c, val in enumerate(row):
                    if val: self.tetris_grid[self.current_piece["y"] + r][self.current_piece["x"] + c] = self.current_piece["color"]
            self.tetris_grid = [row for row in self.tetris_grid if any(x == 0 for x in row)]
            while len(self.tetris_grid) < 20: self.tetris_grid.insert(0, [0]*10)
            self.spawn_tetris_piece()
        self.dibujar_tetris()
        self.window.after(500, self.loop_tetris)

    def dibujar_tetris(self):
        self.canvas_tetris.delete("all")
        for r in range(20):
            for c in range(10):
                if self.tetris_grid[r][c]:
                    x, y = c*25, r*25
                    self.canvas_tetris.create_rectangle(x, y, x+25, y+25, fill=self.tetris_grid[r][c], outline="#333")
        if self.current_piece:
            for r, row in enumerate(self.current_piece["shape"]):
                for c, val in enumerate(row):
                    if val:
                        x, y = (self.current_piece["x"]+c)*25, (self.current_piece["y"]+r)*25
                        self.canvas_tetris.create_rectangle(x, y, x+25, y+25, fill=self.current_piece["color"], outline="#333")

    # --- SPACE INVADERS ---
    def abrir_space_invaders(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        self._crear_header_extras("SPACE INVADERS")
        
        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(expand=True, fill="both", padx=20, pady=10)
        
        self.si_width = 600
        self.si_height = 400
        self.canvas_si = tk.Canvas(content, width=self.si_width, height=self.si_height, bg="#111", highlightthickness=1, highlightbackground=self.color_tema)
        self.canvas_si.pack(pady=10)
        
        self.lbl_si_score = tk.Label(content, text="PUNTUACIÓN: 0 | NIVEL: 1", fg="white", bg="black", font=("Consolas", 12, "bold"))
        self.lbl_si_score.pack()
        
        tk.Button(content, text=" INICIAR JUEGO ", bg=self.color_tema, fg="black", font=("Arial", 10, "bold"), command=self.iniciar_space_invaders).pack(pady=10)
        tk.Label(content, text="A/D o Flechas: Mover | Espacio: Disparar", fg="#666", bg="black").pack()
        
        # Bindings
        self.window.bind("<Left>", lambda e: [self.mover_nave_si(-1), "break"][1])
        self.window.bind("<Right>", lambda e: [self.mover_nave_si(1), "break"][1])
        self.window.bind("a", lambda e: [self.mover_nave_si(-1), "break"][1])
        self.window.bind("A", lambda e: [self.mover_nave_si(-1), "break"][1])
        self.window.bind("d", lambda e: [self.mover_nave_si(1), "break"][1])
        self.window.bind("D", lambda e: [self.mover_nave_si(1), "break"][1])
        self.window.bind("<space>", lambda e: [self.disparar_si(), "break"][1])

    def iniciar_space_invaders(self):
        if hasattr(self, 'si_running') and self.si_running: return
        self.si_running = True
        self.si_score = 0
        self.si_level = 1
        self.lbl_si_score.config(text="PUNTUACIÓN: 0 | NIVEL: 1")
        
        # Player
        self.si_player = {"x": self.si_width // 2, "y": self.si_height - 30, "w": 30, "h": 20}
        
        self.iniciar_nivel_si()
        self.loop_space_invaders()

    def iniciar_nivel_si(self):
        # Enemies
        self.si_enemies = []
        rows = 4
        cols = 8
        for r in range(rows):
            for c in range(cols):
                self.si_enemies.append({
                    "x": 50 + c * 50,
                    "y": 30 + r * 40,
                    "w": 30, "h": 20,
                    "alive": True
                })
        self.si_enemy_dir = 1
        self.si_enemy_speed = 2 + (self.si_level - 1) * 0.5 # Más rápido cada nivel
        
        # Projectiles
        self.si_bullets = []
        self.si_enemy_bullets = []

        # Escudos (Se regeneran cada nivel)
        self.si_shields = []
        shield_y = self.si_height - 80
        for i in range(4):
            base_x = 80 + i * 130
            for row in range(3):
                for col in range(4):
                    self.si_shields.append({
                        "x": base_x + col * 10, "y": shield_y + row * 10,
                        "w": 10, "h": 10, "alive": True
                    })

    def mover_nave_si(self, dx):
        if not self.si_running: return
        new_x = self.si_player["x"] + dx * 20
        if 0 < new_x < self.si_width:
            self.si_player["x"] = new_x
            self.dibujar_si()

    def disparar_si(self):
        if not self.si_running: return
        # Limit bullets
        if len(self.si_bullets) < 3:
            self.si_bullets.append({"x": self.si_player["x"], "y": self.si_player["y"] - 10})

    def loop_space_invaders(self):
        if not self.si_running: return
        
        # Move player bullets
        for b in self.si_bullets:
            b["y"] -= 10
        self.si_bullets = [b for b in self.si_bullets if b["y"] > 0]
        
        # Move enemy bullets
        for b in self.si_enemy_bullets:
            b["y"] += 5 + (self.si_level * 0.5)
        self.si_enemy_bullets = [b for b in self.si_enemy_bullets if b["y"] < self.si_height]

        # Enemy shooting (Probabilidad aumenta con nivel)
        shoot_chance = 0.02 + (self.si_level * 0.005)
        if random.random() < shoot_chance:
            alive_enemies = [e for e in self.si_enemies if e["alive"]]
            if alive_enemies:
                shooter = random.choice(alive_enemies)
                self.si_enemy_bullets.append({"x": shooter["x"], "y": shooter["y"] + 10})

        # Move enemies
        move_down = False
        for e in self.si_enemies:
            if not e["alive"]: continue
            e["x"] += self.si_enemy_dir * self.si_enemy_speed
            if e["x"] > self.si_width - 40 or e["x"] < 10:
                move_down = True
        
        if move_down:
            self.si_enemy_dir *= -1
            for e in self.si_enemies:
                e["y"] += 20
                if e["y"] > self.si_height - 100 and e["alive"]:
                    self.game_over_si()
                    return

        # Collisions: Player Bullets vs Enemies & Shields
        for b in self.si_bullets[:]:
            hit = False
            for e in self.si_enemies:
                if e["alive"]:
                    if (e["x"] - e["w"]/2 < b["x"] < e["x"] + e["w"]/2) and \
                       (e["y"] - e["h"]/2 < b["y"] < e["y"] + e["h"]/2):
                        e["alive"] = False
                        self.si_bullets.remove(b)
                        self.si_score += 100
                        self.lbl_si_score.config(text=f"PUNTUACIÓN: {self.si_score} | NIVEL: {self.si_level}")
                        hit = True
                        break
            if hit: continue
            
            # Vs Shields
            for s in self.si_shields:
                if s["alive"]:
                    if (s["x"] < b["x"] < s["x"] + s["w"]) and (s["y"] < b["y"] < s["y"] + s["h"]):
                        s["alive"] = False
                        if b in self.si_bullets: self.si_bullets.remove(b)
                        break

        # Collisions: Enemy Bullets vs Player & Shields
        px, py = self.si_player["x"], self.si_player["y"]
        for b in self.si_enemy_bullets[:]:
            # Vs Player
            if (px - 15 < b["x"] < px + 15) and (py - 15 < b["y"] < py + 10):
                self.game_over_si()
                return
            
            # Vs Shields
            hit_shield = False
            for s in self.si_shields:
                if s["alive"]:
                    if (s["x"] < b["x"] < s["x"] + s["w"]) and (s["y"] < b["y"] < s["y"] + s["h"]):
                        s["alive"] = False
                        self.si_enemy_bullets.remove(b)
                        hit_shield = True
                        break
            if hit_shield: continue

        # Check win (Next Level)
        if not any(e["alive"] for e in self.si_enemies):
            self.si_level += 1
            self.lbl_si_score.config(text=f"PUNTUACIÓN: {self.si_score} | NIVEL: {self.si_level}")
            # Mensaje breve de nivel
            self.canvas_si.create_text(self.si_width//2, self.si_height//2, text=f"NIVEL {self.si_level}", fill="lime", font=("Arial", 30, "bold"))
            self.window.after(1000, lambda: (self.iniciar_nivel_si(), self.loop_space_invaders()))
            return

        self.dibujar_si()
        self.window.after(50, self.loop_space_invaders)

    def dibujar_si(self):
        self.canvas_si.delete("all")
        
        # Player
        px, py = self.si_player["x"], self.si_player["y"]
        self.canvas_si.create_polygon(px, py-15, px-15, py+10, px+15, py+10, fill=self.color_secundario)
        
        # Enemies (Flechas rojas hacia abajo)
        for e in self.si_enemies:
            if e["alive"]:
                ex, ey = e["x"], e["y"]
                self.canvas_si.create_polygon(ex-10, ey-10, ex+10, ey-10, ex, ey+10, fill="red", outline="darkred")
        
        # Shields
        for s in self.si_shields:
            if s["alive"]:
                self.canvas_si.create_rectangle(s["x"], s["y"], s["x"]+s["w"], s["y"]+s["h"], fill="cyan", outline="")
        
        # Bullets
        for b in self.si_bullets:
            self.canvas_si.create_line(b["x"], b["y"], b["x"], b["y"]-10, fill="yellow", width=3)
        
        for b in self.si_enemy_bullets:
            self.canvas_si.create_line(b["x"], b["y"], b["x"], b["y"]+10, fill="#ff00ff", width=3)

    def game_over_si(self):
        self.si_running = False
        self.dibujar_si()
        self.canvas_si.create_text(self.si_width//2, self.si_height//2, text="GAME OVER", fill="red", font=("Arial", 30, "bold"))

    def abrir_paint_ventana(self, modo):
        self.setup_extras_tab()
        
        top = tk.Toplevel(self.window)
        top.title(f"BLITZO PAINT - {modo}")
        top.geometry("1100x750")
        top.config(bg="black")
        top.attributes("-topmost", True)
        
        self.abrir_paint(modo, target_window=top)

    def abrir_paint(self, modo, target_window=None):
        parent = target_window if target_window else self.tab_extras
        
        if not target_window:
            for w in self.tab_extras.winfo_children(): w.destroy()

        # Header con botón volver
        header = tk.Frame(parent, bg="black")
        header.pack(fill="x", pady=10, padx=20)
        cmd_volver = target_window.destroy if target_window else self.setup_extras_tab
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=cmd_volver).pack(side="left")
        tk.Label(header, text=f"DIBUJO - MODO {modo}", fg=self.color_tema, bg="black", font=("Consolas", 12, "bold")).pack(side="left", padx=20)

        # Botones de cambio de panel (Solo en modo LIBRE)
        if modo == "LIBRE":
            tk.Button(header, text=" CAPAS ", bg="#333", fg="white", bd=0, font=("Arial", 9, "bold"),
                      command=lambda: self.mostrar_panel_herramientas("capas")).pack(side="right", padx=5)
            tk.Button(header, text=" HERRAMIENTAS ", bg="#333", fg="white", bd=0, font=("Arial", 9, "bold"),
                      command=lambda: self.mostrar_panel_herramientas("general")).pack(side="right", padx=5)
        
        if not target_window:
            tk.Button(header, text=" ↗ VENTANA ", bg="#222", fg=self.color_secundario, bd=0, font=("Arial", 9, "bold"),
                      command=lambda: self.abrir_paint_ventana(modo)).pack(side="left", padx=5)

        # Lienzo de Paint
        frame_dibujos = tk.LabelFrame(parent, text=" LIENZO ", bg="black", fg=self.color_secundario, font=("Consolas", 10, "bold"))
        frame_dibujos.pack(fill="both", expand=True, padx=20, pady=10)

        # --- BARRA INFERIOR (CONTROLES) ---
        # La empaquetamos PRIMERO con side="bottom" para asegurar que siempre se vea
        frame_controles = tk.Frame(frame_dibujos, bg="black")
        frame_controles.pack(side="bottom", fill="x", pady=5)

        tk.Button(frame_controles, text=" LIMPIAR ", bg="#330000", fg="red", bd=0, font=("Arial", 9, "bold"),
                  command=lambda: self.canvas_paint.delete("all")).pack(side="right", padx=5)

        tk.Button(frame_controles, text=" 💾 GUARDAR ", bg="#003300", fg="#00ff00", bd=0, font=("Arial", 9, "bold"),
                  command=self.guardar_dibujo).pack(side="right", padx=5)

        if modo == "LIBRE":
            tk.Button(frame_controles, text=" 📥 IMPORTAR ", bg="#222", fg=self.color_secundario, bd=0, font=("Arial", 9, "bold"),
                      command=self.importar_imagen).pack(side="right", padx=5)
            
            self.btn_proy = tk.Button(frame_controles, text=" 📁 PROYECTO ", bg="#332200", fg="orange", bd=0, font=("Arial", 9, "bold"),
                      command=self.mostrar_menu_proyecto)
            self.btn_proy.pack(side="right", padx=5)

        # Contenedor horizontal (Canvas + Herramientas laterales)
        container = tk.Frame(frame_dibujos, bg="black")
        container.pack(side="top", fill="both", expand=True, padx=5, pady=5)

        self.canvas_paint = tk.Canvas(container, bg="white", cursor="crosshair")
        self.canvas_paint.pack(side="left", fill="both", expand=True)
        self.canvas_paint.bind("<Button-1>", self.iniciar_trazo)
        self.canvas_paint.bind("<B1-Motion>", self.pintar)
        self.canvas_paint.bind("<ButtonPress-3>", lambda e: self.canvas_paint.scan_mark(e.x, e.y))
        self.canvas_paint.bind("<B3-Motion>", lambda e: self.canvas_paint.scan_dragto(e.x, e.y, gain=1))
        self.canvas_paint.bind("<MouseWheel>", self.on_mouse_wheel)

        self.current_layer = 1
        self.layer_btns = {}
        self.layer_visibility = {}
        self.max_layer_count = 0
        self.current_zoom = 1.0

        # Barra lateral de herramientas (Solo en modo LIBRE)
        if modo == "LIBRE":
            self.tools_frame = tk.Frame(container, bg="black", width=60)
            self.tools_frame.pack(side="right", fill="y", padx=(5, 0))
            
            # --- PANEL GENERAL ---
            self.tool_panel_general = tk.Frame(self.tools_frame, bg="black")
            
            tk.Label(self.tool_panel_general, text="GROSOR", fg="white", bg="black", font=("Arial", 8, "bold")).pack(pady=(0, 5))
            
            # Slider vertical invertido (50 arriba)
            self.scl_grosor = tk.Scale(self.tool_panel_general, from_=50, to=1, orient="vertical", bg="black", fg="white", 
                           troughcolor="#333", highlightthickness=0, length=200, width=20,
                           command=lambda v: setattr(self, 'pincel_size', int(v)))
            self.scl_grosor.set(getattr(self, 'pincel_size', 3))
            self.scl_grosor.pack(fill="y", expand=False)

            # Zoom
            tk.Label(self.tool_panel_general, text="ZOOM", fg="white", bg="black", font=("Arial", 8, "bold")).pack(pady=(15, 5))
            self.scl_zoom = tk.Scale(self.tool_panel_general, from_=3.0, to=0.5, resolution=0.1, orient="vertical", bg="black", fg="white", 
                           troughcolor="#333", highlightthickness=0, length=150, width=20,
                           command=self.aplicar_zoom)
            self.scl_zoom.set(1.0)
            self.scl_zoom.pack(fill="y", expand=False)

            # --- PANEL CAPAS ---
            self.tool_panel_layers = tk.Frame(self.tools_frame, bg="black")
            
            tk.Label(self.tool_panel_layers, text="CAPAS", fg="white", bg="black", font=("Arial", 8, "bold")).pack(pady=(0, 5))
            
            tk.Button(self.tool_panel_layers, text=" + CAPA ", bg="#222", fg="white", bd=0, font=("Arial", 8),
                      command=self.add_new_layer).pack(fill="x", pady=2)
            
            self.layers_container = tk.Frame(self.tool_panel_layers, bg="black")
            self.layers_container.pack(fill="both", expand=True)
            
            for i in range(3): self.add_new_layer(init=True)
            
            self.select_layer(1)
            
            # Mostrar panel general por defecto
            self.mostrar_panel_herramientas("general")

        self.pincel_color = "black"
        self.tool_mode = "pincel"
        
        if modo == "LIBRE":
            # Botones de herramientas
            self.btn_pincel = tk.Button(frame_controles, text=" 🖌 PINCEL ", bg="#333", fg="white", bd=0, 
                      command=lambda: self.set_tool('pincel'))
            self.btn_pincel.pack(side="left", padx=5)
            
            self.btn_borrador = tk.Button(frame_controles, text=" 🧼 BORRADOR ", bg="#333", fg="white", bd=0, 
                      command=lambda: self.set_tool('borrador'))
            self.btn_borrador.pack(side="left", padx=5)

            tk.Button(frame_controles, text=" 🎨 PALETA ", bg="#333", fg="white", bd=0, font=("Arial", 9, "bold"),
                      command=self.seleccionar_color_libre).pack(side="left", padx=5)
            self.lbl_color_muestra = tk.Label(frame_controles, width=4, bg=self.pincel_color)
            self.lbl_color_muestra.pack(side="left", padx=5)
            
            self.update_tool_visuals()
        else:
            tk.Label(frame_controles, text="Color:", fg="white", bg="black").pack(side="left", padx=5)
            colores = ["black", "red", "blue", "green", "#ff6600", "purple"]
            for c in colores:
                tk.Button(frame_controles, bg=c, width=2, bd=0, 
                          command=lambda col=c: [setattr(self, 'pincel_color', col), setattr(self, 'tool_mode', 'pincel')]).pack(side="left", padx=2)

    def mostrar_panel_herramientas(self, panel):
        """ Cambia el contenido de la barra lateral de dibujo """
        self.tool_panel_general.pack_forget()
        self.tool_panel_layers.pack_forget()
        
        if panel == "general":
            self.tool_panel_general.pack(fill="both", expand=True)
        elif panel == "capas":
            self.tool_panel_layers.pack(fill="both", expand=True)

    def aplicar_zoom(self, valor):
        """ Aplica zoom al canvas de dibujo """
        try:
            factor = float(valor)
            if not hasattr(self, 'current_zoom'): self.current_zoom = 1.0
            scale = factor / self.current_zoom
            self.canvas_paint.scale("all", 0, 0, scale, scale)
            self.current_zoom = factor
        except Exception as e:
            print(f"Error zoom: {e}")

    def set_tool(self, mode):
        self.tool_mode = mode
        self.update_tool_visuals()

    def update_tool_visuals(self):
        if not hasattr(self, 'btn_pincel'): return
        
        # Reset styles
        self.btn_pincel.config(bg="#333", fg="white", relief="flat", bd=0)
        self.btn_borrador.config(bg="#333", fg="white", relief="flat", bd=0)
        
        if self.tool_mode == 'pincel':
            self.btn_pincel.config(bg=self.color_tema, fg="black", relief="sunken", bd=2)
        elif self.tool_mode == 'borrador':
            self.btn_borrador.config(bg=self.color_tema, fg="black", relief="sunken", bd=2)

    def add_new_layer(self, init=False):
        self.max_layer_count += 1
        layer_id = self.max_layer_count
        self.layer_visibility[layer_id] = True
        
        f_l = tk.Frame(self.layers_container, bg="black")
        f_l.pack(side="bottom", fill="x", pady=1)
        
        btn_vis = tk.Button(f_l, text="👁", bg="#222", fg=self.color_secundario, bd=0, width=2, 
                            command=lambda l=layer_id: self.toggle_layer_vis(l))
        btn_vis.pack(side="left")
        
        btn_sel = tk.Button(f_l, text=f"C{layer_id}", bg="#333", fg="white", bd=0, width=3, 
                            command=lambda l=layer_id: self.select_layer(l))
        btn_sel.pack(side="left", padx=2)
        
        # Botón borrar capa
        btn_del = tk.Button(f_l, text="x", bg="#330000", fg="red", bd=0, width=2,
                            command=lambda l=layer_id: self.delete_layer(l))
        btn_del.pack(side="left")
        
        self.layer_btns[layer_id] = btn_sel
        self.layer_btns[layer_id].vis_btn = btn_vis
        self.layer_btns[layer_id].frame = f_l
        
        if not init: self.select_layer(layer_id)

    def delete_layer(self, layer_id):
        self.canvas_paint.delete(f"layer_{layer_id}")
        
        if layer_id in self.layer_btns:
            self.layer_btns[layer_id].frame.destroy()
            del self.layer_btns[layer_id]
            
        if layer_id in self.layer_visibility:
            del self.layer_visibility[layer_id]
            
        if self.current_layer == layer_id:
            if self.layer_btns:
                self.select_layer(list(self.layer_btns.keys())[-1])
            else:
                self.add_new_layer()

    def importar_imagen(self):
        path = filedialog.askopenfilename(filetypes=[("Imágenes", "*.png;*.jpg;*.jpeg;*.bmp")])
        if not path: return
        
        try:
            pil_img = Image.open(path)
            # Redimensionar si es muy grande para que quepa
            cw = self.canvas_paint.winfo_width()
            ch = self.canvas_paint.winfo_height()
            
            if pil_img.width > cw or pil_img.height > ch:
                pil_img.thumbnail((cw, ch))
                
            tk_img = ImageTk.PhotoImage(pil_img)
            
            if not hasattr(self, 'imported_images'): self.imported_images = []
            self.imported_images.append(tk_img) # Mantener referencia
            
            layer = self.current_layer
            item_id = self.canvas_paint.create_image(cw//2, ch//2, image=tk_img, tags=(f"layer_{layer}", "img"))
            
            if not hasattr(self, 'canvas_pil_images'): self.canvas_pil_images = {}
            self.canvas_pil_images[item_id] = pil_img
            
        except Exception as e:
            print(f"Error importando: {e}")

    def mostrar_menu_proyecto(self):
        menu = tk.Menu(self.window, tearoff=0, bg="#222", fg="white")
        menu.add_command(label="💾 Guardar Proyecto", command=self.guardar_proyecto)
        menu.add_command(label="📂 Abrir Proyecto", command=self.abrir_proyecto)
        menu.add_separator()
        menu.add_command(label="📤 Exportar Capas (PNG)", command=self.guardar_capas)
        
        try:
            x = self.btn_proy.winfo_rootx()
            y = self.btn_proy.winfo_rooty() + self.btn_proy.winfo_height()
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def guardar_proyecto(self):
        folder = filedialog.askdirectory(title="Seleccionar Carpeta para Guardar Proyecto")
        if not folder: return
        
        try:
            if not os.path.exists(folder): os.makedirs(folder)
            
            data = {
                "layers": self.max_layer_count,
                "items": []
            }
            
            for item in self.canvas_paint.find_all():
                tags = self.canvas_paint.gettags(item)
                itype = self.canvas_paint.type(item)
                
                item_data = {
                    "type": itype,
                    "tags": tags,
                }
                
                if itype == "line":
                    item_data["coords"] = self.canvas_paint.coords(item)
                    item_data["fill"] = self.canvas_paint.itemcget(item, "fill")
                    item_data["width"] = self.canvas_paint.itemcget(item, "width")
                elif itype == "image":
                    if hasattr(self, 'canvas_pil_images') and item in self.canvas_pil_images:
                        img_name = f"img_{item}.png"
                        self.canvas_pil_images[item].save(os.path.join(folder, img_name))
                        item_data["image_file"] = img_name
                        item_data["coords"] = self.canvas_paint.coords(item)
                
                data["items"].append(item_data)
                
            with open(os.path.join(folder, "proyecto.json"), "w") as f:
                json.dump(data, f)
                
            messagebox.showinfo("Éxito", "Proyecto guardado correctamente.")
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar el proyecto: {e}")

    def abrir_proyecto(self):
        folder = filedialog.askdirectory(title="Seleccionar Carpeta de Proyecto")
        if not folder: return
        
        json_path = os.path.join(folder, "proyecto.json")
        if not os.path.exists(json_path):
            messagebox.showerror("Error", "No se encontró archivo de proyecto válido.")
            return
            
        try:
            with open(json_path, "r") as f:
                data = json.load(f)
            
            self.canvas_paint.delete("all")
            self.canvas_pil_images = {}
            self.imported_images = []
            
            # Reiniciar capas
            for btn in self.layer_btns.values():
                btn.frame.destroy()
            self.layer_btns = {}
            self.layer_visibility = {}
            self.max_layer_count = 0
            
            # Recrear capas
            count = data.get("layers", 1)
            for i in range(count):
                self.add_new_layer(init=True)
            self.select_layer(1)
            
            # Recrear items
            for item in data["items"]:
                itype = item["type"]
                tags = tuple(item["tags"])
                
                if itype == "line":
                    self.canvas_paint.create_line(item["coords"], fill=item["fill"], width=item["width"], 
                                                  capstyle=tk.ROUND, smooth=True, tags=tags)
                elif itype == "image":
                    img_path = os.path.join(folder, item["image_file"])
                    if os.path.exists(img_path):
                        pil_img = Image.open(img_path)
                        tk_img = ImageTk.PhotoImage(pil_img)
                        self.imported_images.append(tk_img)
                        item_id = self.canvas_paint.create_image(item["coords"], image=tk_img, tags=tags)
                        self.canvas_pil_images[item_id] = pil_img
                        
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir el proyecto: {e}")

    def guardar_capas(self):
        folder = filedialog.askdirectory(title="Seleccionar carpeta para exportar capas")
        if not folder: return
        
        estado_previo = self.layer_visibility.copy()
        
        try:
            # Ocultar todo
            for l in self.layer_btns:
                self.canvas_paint.itemconfigure(f"layer_{l}", state='hidden')
            
            for l in self.layer_btns:
                self.canvas_paint.itemconfigure(f"layer_{l}", state='normal')
                self.window.update()
                time.sleep(0.1)
                
                x = self.canvas_paint.winfo_rootx()
                y = self.canvas_paint.winfo_rooty()
                w = self.canvas_paint.winfo_width()
                h = self.canvas_paint.winfo_height()
                ImageGrab.grab().crop((x, y, x+w, y+h)).save(os.path.join(folder, f"capa_{l}.png"))
                
                self.canvas_paint.itemconfigure(f"layer_{l}", state='hidden')
        finally:
            for l, vis in estado_previo.items():
                self.canvas_paint.itemconfigure(f"layer_{l}", state='normal' if vis else 'hidden')

    def guardar_dibujo(self):
        try:
            file_path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG files", "*.png")])
            if file_path:
                x = self.canvas_paint.winfo_rootx()
                y = self.canvas_paint.winfo_rooty()
                w = self.canvas_paint.winfo_width()
                h = self.canvas_paint.winfo_height()
                ImageGrab.grab().crop((x, y, x+w, y+h)).save(file_path)
        except Exception as e:
            print(f"Error guardando: {e}")

    def select_layer(self, layer):
        self.current_layer = layer
        for l, btn in self.layer_btns.items():
            if l == layer:
                btn.config(bg=self.color_tema, fg="black")
            else:
                btn.config(bg="#333", fg="white")

    def toggle_layer_vis(self, layer):
        vis = not self.layer_visibility.get(layer, True)
        self.layer_visibility[layer] = vis
        state = 'normal' if vis else 'hidden'
        self.canvas_paint.itemconfigure(f"layer_{layer}", state=state)
        if layer in self.layer_btns:
            self.layer_btns[layer].vis_btn.config(fg=self.color_secundario if vis else "#555")

    def seleccionar_color_libre(self):
        color = colorchooser.askcolor(title="Selecciona un color")[1]
        if color:
            self.pincel_color = color
            if hasattr(self, 'lbl_color_muestra'):
                self.lbl_color_muestra.config(bg=color)
            self.set_tool('pincel')

    def on_mouse_wheel(self, event):
        # 0x0004 es la máscara para Control en Windows
        if event.state & 0x0004:
            # Control + Rueda: Ajustar Grosor
            current = getattr(self, 'pincel_size', 3)
            delta = 1 if event.delta > 0 else -1
            new_size = max(1, min(50, current + delta))
            self.pincel_size = new_size
            if hasattr(self, 'scl_grosor'):
                self.scl_grosor.set(new_size)
        else:
            # Rueda sola: Ajustar Zoom
            if not hasattr(self, 'scl_zoom'): return
            current_zoom = self.scl_zoom.get()
            delta = 0.1 if event.delta > 0 else -0.1
            new_zoom = max(0.5, min(3.0, current_zoom + delta))
            self.scl_zoom.set(new_zoom)
            self.aplicar_zoom(new_zoom)

    def iniciar_trazo(self, event):
        # Usar canvasx/canvasy para corregir coordenadas con zoom/scroll
        self.last_x = self.canvas_paint.canvasx(event.x)
        self.last_y = self.canvas_paint.canvasy(event.y)
        
        # OPTIMIZACIÓN: Crear objeto de línea único al inicio del trazo
        if getattr(self, 'tool_mode', 'pincel') == 'pincel':
            width = getattr(self, 'pincel_size', 3)
            layer_tag = f"layer_{getattr(self, 'current_layer', 1)}"
            color = self.pincel_color
            
            self.current_line_id = self.canvas_paint.create_line(
                self.last_x, self.last_y, self.last_x, self.last_y,
                fill=color, width=width, capstyle=tk.ROUND, joinstyle=tk.ROUND, 
                smooth=True, tags=(layer_tag,)
            )

    def pintar(self, event):
        # Convertir coordenadas de pantalla a coordenadas de lienzo
        x = self.canvas_paint.canvasx(event.x)
        y = self.canvas_paint.canvasy(event.y)
        
        width = getattr(self, 'pincel_size', 3)
        layer_tag = f"layer_{getattr(self, 'current_layer', 1)}"
        
        if getattr(self, 'tool_mode', 'pincel') == 'borrador':
            # Borrado inteligente: Elimina solo objetos de la capa actual
            r = width / 2 + 2
            items = self.canvas_paint.find_overlapping(x-r, y-r, x+r, y+r)
            for item in items:
                if layer_tag in self.canvas_paint.gettags(item):
                    self.canvas_paint.delete(item)
        else:
            # OPTIMIZACIÓN: Extender la línea existente en lugar de crear miles de segmentos
            if hasattr(self, 'current_line_id'):
                # Obtener coordenadas actuales
                coords = self.canvas_paint.coords(self.current_line_id)
                # Añadir nuevo punto si hay distancia suficiente (evita sobrecarga)
                if len(coords) >= 2:
                    dx = x - coords[-2]
                    dy = y - coords[-1]
                    if dx*dx + dy*dy > 4: # > 2 pixels de distancia
                        coords.extend([x, y])
                        self.canvas_paint.coords(self.current_line_id, *coords)
            else:
                # Fallback
                color = self.pincel_color
                self.canvas_paint.create_line((self.last_x, self.last_y, x, y), 
                                              fill=color, width=width, capstyle=tk.ROUND, smooth=True, tags=(layer_tag,))
            
        self.last_x, self.last_y = x, y

    def abrir_ruleta(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        
        # Header
        header = tk.Frame(self.tab_extras, bg="black")
        header.pack(fill="x", pady=10, padx=20)
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=self.setup_extras_tab).pack(side="left")
        tk.Label(header, text="RULETA DE LA SUERTE", fg=self.color_tema, bg="black", font=("Consolas", 12, "bold")).pack(side="left", padx=20)

        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(fill="both", expand=True, padx=20, pady=10)

        # Left: Controls
        left_panel = tk.Frame(content, bg="#111", padx=10, pady=10)
        left_panel.pack(side="left", fill="y", padx=(0, 10))

        tk.Label(left_panel, text="ELEMENTOS:", fg="white", bg="#111").pack(anchor="w")
        
        self.entry_item_ruleta = tk.Entry(left_panel, bg="#222", fg="white", insertbackground="white", bd=0, font=("Arial", 11))
        self.entry_item_ruleta.pack(fill="x", pady=5)
        self.entry_item_ruleta.bind("<Return>", self.agregar_item_ruleta)

        btn_add = tk.Button(left_panel, text="AGREGAR", bg="#333", fg="white", bd=0, command=self.agregar_item_ruleta)
        btn_add.pack(fill="x", pady=5)

        self.listbox_ruleta = tk.Listbox(left_panel, bg="#000", fg="white", bd=0, highlightthickness=0, font=("Arial", 10))
        self.listbox_ruleta.pack(fill="both", expand=True, pady=5)

        btn_clear = tk.Button(left_panel, text="LIMPIAR", bg="#330000", fg="red", bd=0, command=lambda: self.listbox_ruleta.delete(0, tk.END))
        btn_clear.pack(fill="x")

        # Right: Display
        right_panel = tk.Frame(content, bg="black")
        right_panel.pack(side="right", fill="both", expand=True)

        self.lbl_resultado_ruleta = tk.Label(right_panel, text="?", font=("Arial", 48, "bold"), fg=self.color_secundario, bg="black")
        self.lbl_resultado_ruleta.pack(expand=True)

        self.btn_girar = tk.Button(right_panel, text=" ¡ GIRAR ! ", bg=self.color_tema, fg="black", font=("Arial", 14, "bold"), 
                                   command=self.girar_ruleta)
        self.btn_girar.pack(pady=20, ipadx=20, ipady=10)

    def agregar_item_ruleta(self, event=None):
        text = self.entry_item_ruleta.get().strip()
        if text:
            self.listbox_ruleta.insert(tk.END, text)
            self.entry_item_ruleta.delete(0, tk.END)

    def girar_ruleta(self):
        items = self.listbox_ruleta.get(0, tk.END)
        if not items: return
        
        self.btn_girar.config(state="disabled")
        self.animar_ruleta(items, 0, 50, random.randint(10, 20))

    def animar_ruleta(self, items, index, delay, steps_left):
        if steps_left > 0:
            # Cycle items
            current_item = items[index % len(items)]
            self.lbl_resultado_ruleta.config(text=current_item, fg=random.choice(["white", self.color_tema, self.color_secundario]))
            
            # Increase delay to simulate slowing down
            new_delay = delay + int((50 - steps_left) * 0.5) 
            if steps_left < 10: new_delay += 30
            
            self.window.after(delay, lambda: self.animar_ruleta(items, index + 1, new_delay, steps_left - 1))
        else:
            # Final result
            final_item = items[index % len(items)]
            self.lbl_resultado_ruleta.config(text=final_item, fg="#00ff00") # Green for winner
            self.btn_girar.config(state="normal")

    def abrir_secuencias(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        
        # Header
        header = tk.Frame(self.tab_extras, bg="black")
        header.pack(fill="x", pady=10, padx=20)
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=self.setup_extras_tab).pack(side="left")
        tk.Label(header, text="GESTOR DE SECUENCIAS", fg=self.color_tema, bg="black", font=("Consolas", 12, "bold")).pack(side="left", padx=20)
        
        tk.Button(header, text=" + NUEVA SECUENCIA ", bg="#222", fg=self.color_secundario, bd=0, font=("Arial", 9, "bold"),
                  command=self.vista_crear_secuencia).pack(side="right", padx=5)

        # Content
        self.frame_secuencias = tk.Frame(self.tab_extras, bg="black")
        self.frame_secuencias.pack(fill="both", expand=True, padx=20, pady=10)
        
        self.cargar_secuencias_ui()

    def cargar_secuencias_ui(self):
        for w in self.frame_secuencias.winfo_children(): w.destroy()
        
        sequences = self.cargar_secuencias_data()
        
        if not sequences:
            tk.Label(self.frame_secuencias, text="No hay secuencias configuradas.", fg="#666", bg="black").pack(pady=20)
            return

        for seq in sequences:
            row = tk.Frame(self.frame_secuencias, bg="#111", pady=5, padx=5)
            row.pack(fill="x", pady=2)
            
            tk.Label(row, text=seq['nombre'], fg="white", bg="#111", font=("Consolas", 11, "bold")).pack(side="left", padx=10)
            tk.Label(row, text=f"({len(seq['pasos'])} programas)", fg="#888", bg="#111", font=("Arial", 9)).pack(side="left")
            
            if seq.get('atajo'):
                tk.Label(row, text=f"[{seq['atajo']}]", fg=self.color_tema, bg="#111", font=("Arial", 8)).pack(side="left", padx=5)
            
            tk.Button(row, text=" ▶ EJECUTAR ", bg="#004400", fg="#00ff00", bd=0, font=("Arial", 9, "bold"),
                      command=lambda s=seq: self.ejecutar_secuencia(s)).pack(side="right", padx=5)
            
            tk.Button(row, text=" 🗑 ", bg="#440000", fg="red", bd=0,
                      command=lambda s=seq: self.borrar_secuencia(s)).pack(side="right", padx=5)
            
            tk.Button(row, text=" ✏ ", bg="#333", fg=self.color_secundario, bd=0, font=("Arial", 9, "bold"),
                      command=lambda s=seq: self.vista_crear_secuencia(s)).pack(side="right", padx=5)

            tk.Button(row, text=" ⌨ ", bg="#333", fg=self.color_tema, bd=0, font=("Arial", 9, "bold"),
                      command=lambda s=seq: self.asignar_atajo(s)).pack(side="right", padx=5)

    def vista_crear_secuencia(self, seq_editar=None):
        for w in self.tab_extras.winfo_children(): w.destroy()
        
        # Header
        header = tk.Frame(self.tab_extras, bg="black")
        header.pack(fill="x", pady=10, padx=20)
        tk.Button(header, text=" < CANCELAR ", bg="#222", fg="white", bd=0, command=self.abrir_secuencias).pack(side="left")
        tk.Label(header, text="NUEVA SECUENCIA", fg=self.color_tema, bg="black", font=("Consolas", 12, "bold")).pack(side="left", padx=20)
        if seq_editar: header.winfo_children()[1].config(text="EDITAR SECUENCIA")
        
        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(fill="both", expand=True, padx=20, pady=10)
        
        tk.Label(content, text="NOMBRE DE LA SECUENCIA:", fg="white", bg="black").pack(anchor="w")
        self.ent_seq_name = tk.Entry(content, bg="#222", fg="white", insertbackground="white", bd=0, font=("Consolas", 11))
        self.ent_seq_name.pack(fill="x", pady=5)
        
        tk.Label(content, text="PROGRAMAS A EJECUTAR:", fg="white", bg="black").pack(anchor="w", pady=(10, 0))
        
        self.list_seq_steps = tk.Listbox(content, bg="#111", fg="white", bd=0, highlightthickness=0)
        self.list_seq_steps.pack(fill="both", expand=True, pady=5)
        
        btn_frame = tk.Frame(content, bg="black")
        btn_frame.pack(fill="x", pady=5)
        
        tk.Button(btn_frame, text=" + AÑADIR PROGRAMA ", bg="#333", fg=self.color_secundario, bd=0, command=self.add_program_step).pack(side="left", fill="x", expand=True, padx=(0, 5))
        tk.Button(btn_frame, text=" - QUITAR SELECCIONADO ", bg="#333", fg="red", bd=0, command=self.remove_program_step).pack(side="left", fill="x", expand=True, padx=(5, 0))
        
        tk.Button(content, text=" GUARDAR SECUENCIA ", bg=self.color_tema, fg="black", font=("Arial", 11, "bold"),
                  command=self.guardar_nueva_secuencia).pack(fill="x", pady=20)
        
        self.temp_steps = []
        self.seq_en_edicion = seq_editar
        
        if seq_editar:
            self.ent_seq_name.insert(0, seq_editar['nombre'])
            for paso in seq_editar['pasos']:
                if paso['tipo'] == 'programa':
                    self.temp_steps.append(paso['ruta'])
                    self.list_seq_steps.insert(tk.END, os.path.basename(paso['ruta']))

    def add_program_step(self):
        # Ventana emergente para seleccionar aplicación
        top = tk.Toplevel(self.window)
        top.title("Seleccionar Aplicación")
        top.geometry("500x600")
        top.config(bg="#111")
        top.attributes("-topmost", True)
        
        tk.Label(top, text="SELECCIONAR APLICACIÓN", fg=self.color_tema, bg="#111", font=("Consolas", 12, "bold")).pack(pady=10)
        
        # Barra de búsqueda
        search_frame = tk.Frame(top, bg="#111")
        search_frame.pack(fill="x", padx=10)
        tk.Label(search_frame, text="Buscar:", fg="white", bg="#111").pack(side="left")
        entry_search = tk.Entry(search_frame, bg="#222", fg="white", insertbackground="white")
        entry_search.pack(side="left", fill="x", expand=True, padx=5)
        entry_search.focus_set()
        
        # Lista de apps
        list_frame = tk.Frame(top, bg="#111")
        list_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side="right", fill="y")
        
        lb_apps = tk.Listbox(list_frame, bg="#000", fg="white", selectbackground=self.color_tema, selectforeground="black", 
                             yscrollcommand=scrollbar.set, font=("Arial", 10))
        lb_apps.pack(side="left", fill="both", expand=True)
        scrollbar.config(command=lb_apps.yview)
        
        # Cargar aplicaciones del sistema
        apps = self.get_installed_apps()
        
        def filter_apps(event=None):
            query = entry_search.get().lower()
            lb_apps.delete(0, tk.END)
            for name, path in apps:
                if query in name.lower():
                    lb_apps.insert(tk.END, name)
                    
        entry_search.bind("<KeyRelease>", filter_apps)
        
        # Poblado inicial
        for name, path in apps:
            lb_apps.insert(tk.END, name)
            
        def select_app(event=None):
            sel = lb_apps.curselection()
            if sel:
                selected_name = lb_apps.get(sel[0])
                selected_path = next((p for n, p in apps if n == selected_name), None)
                if selected_path:
                    self.temp_steps.append(selected_path)
                    self.list_seq_steps.insert(tk.END, selected_name)
                    top.destroy()
        
        lb_apps.bind("<Double-Button-1>", select_app)
        
        def manual_browse():
            path = filedialog.askopenfilename(filetypes=[("Ejecutables", "*.exe"), ("Todos los archivos", "*.*")])
            if path:
                self.temp_steps.append(path)
                self.list_seq_steps.insert(tk.END, os.path.basename(path))
                top.destroy()

        btn_frame = tk.Frame(top, bg="#111")
        btn_frame.pack(fill="x", pady=10, padx=10)
        
        tk.Button(btn_frame, text="SELECCIONAR", bg=self.color_tema, fg="black", font=("Arial", 10, "bold"), command=select_app).pack(side="left", fill="x", expand=True, padx=5)
        tk.Button(btn_frame, text="BUSCAR ARCHIVO...", bg="#333", fg="white", font=("Arial", 10), command=manual_browse).pack(side="left", fill="x", expand=True, padx=5)

    def get_installed_apps(self):
        apps = []
        # Rutas comunes del Menú Inicio en Windows
        paths = [
            os.path.join(os.environ.get("ProgramData", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
            os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")
        ]
        for path in paths:
            if os.path.exists(path):
                for root, dirs, files in os.walk(path):
                    for file in files:
                        if file.lower().endswith(".lnk"):
                            full_path = os.path.join(root, file)
                            name = os.path.splitext(file)[0]
                            apps.append((name, full_path))
        return sorted(apps, key=lambda x: x[0].lower())

    def remove_program_step(self):
        sel = self.list_seq_steps.curselection()
        if sel:
            idx = sel[0]
            self.list_seq_steps.delete(idx)
            del self.temp_steps[idx]

    def guardar_nueva_secuencia(self):
        name = self.ent_seq_name.get().strip()
        if not name or not self.temp_steps: return
        
        sequences = self.cargar_secuencias_data()
        
        nuevo_obj = {
            "nombre": name,
            "pasos": [{"tipo": "programa", "ruta": p} for p in self.temp_steps],
            "atajo": self.seq_en_edicion.get('atajo') if self.seq_en_edicion else None
        }
        
        if self.seq_en_edicion:
            # Reemplazar existente
            for i, s in enumerate(sequences):
                if s['nombre'] == self.seq_en_edicion['nombre']:
                    sequences[i] = nuevo_obj
                    break
        else:
            sequences.append(nuevo_obj)
        
        self.guardar_secuencias_data(sequences)
        self.visor.cargar_atajos_secuencias() # Recargar atajos
        self.abrir_secuencias()

    def asignar_atajo(self, seq):
        top = tk.Toplevel(self.window)
        top.title("ASIGNAR ATAJO")
        top.geometry("300x150")
        top.config(bg="#111")
        top.attributes("-topmost", True)
        
        tk.Label(top, text=f"Secuencia: {seq['nombre']}", fg="white", bg="#111").pack(pady=10)
        tk.Label(top, text="Presiona la tecla para combinar con SUPR (DELETE)", fg="#888", bg="#111", wraplength=280).pack(pady=5)
        
        lbl_key = tk.Label(top, text="Esperando...", fg="cyan", bg="#111", font=("Arial", 12, "bold"))
        lbl_key.pack(pady=10)
        
        def on_key(event):
            key = event.keysym.lower()
            # Ignorar teclas modificadoras solas
            if key in ["delete", "backspace", "shift_l", "shift_r", "control_l", "control_r", "alt_l", "alt_r"]:
                return 
            
            atajo = f"delete+{key}"
            
            sequences = self.cargar_secuencias_data()
            for s in sequences:
                if s['nombre'] == seq['nombre']:
                    s['atajo'] = atajo
                    break
            self.guardar_secuencias_data(sequences)
            self.visor.cargar_atajos_secuencias()
            top.destroy()
            self.cargar_secuencias_ui()
            messagebox.showinfo("Atajo", f"Asignado: {atajo}")

        top.bind("<Key>", on_key)

    def abrir_drive(self):
        for w in self.tab_extras.winfo_children(): w.destroy()
        
        # Header
        header = tk.Frame(self.tab_extras, bg="black")
        header.pack(fill="x", pady=10, padx=20)
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, command=self.setup_extras_tab).pack(side="left")
        tk.Label(header, text="BLITZO DRIVE", fg=self.color_tema, bg="black", font=("Consolas", 12, "bold")).pack(side="left", padx=20)

        content = tk.Frame(self.tab_extras, bg="black")
        content.pack(fill="both", expand=True, padx=20, pady=10)

        # --- TEXT SLOTS ---
        tk.Label(content, text="RANURAS DE TEXTO (MEMORIA RÁPIDA)", fg="white", bg="black", font=("Consolas", 10, "bold")).pack(anchor="w", pady=(0, 10))
        
        self.drive_entries = []
        
        # Container for slots
        slots_frame = tk.Frame(content, bg="black")
        slots_frame.pack(fill="x", pady=5)

        for i in range(5):
            row = tk.Frame(slots_frame, bg="black", pady=2)
            row.pack(fill="x")
            
            lbl_num = tk.Label(row, text=f"{i+1}.", fg=self.color_secundario, bg="black", width=3)
            lbl_num.pack(side="left")
            
            ent = tk.Entry(row, bg="#1a1a1a", fg="white", insertbackground="white", bd=0, font=("Consolas", 11))
            ent.pack(side="left", fill="x", expand=True, padx=5, ipady=3)
            self.drive_entries.append(ent)
            
            btn_clear = tk.Button(row, text=" X ", bg="#330000", fg="red", bd=0, font=("Arial", 8, "bold"),
                                  command=lambda e=ent: e.delete(0, tk.END))
            btn_clear.pack(side="right", padx=2)

            btn_copy = tk.Button(row, text="COPIAR", bg="#333", fg="white", bd=0, font=("Arial", 8),
                                 command=lambda e=ent: self.copiar_al_portapapeles(e.get()))
            btn_copy.pack(side="right")

        # Save button for text
        tk.Button(content, text=" GUARDAR TEXTOS ", bg=self.color_tema, fg="black", font=("Arial", 10, "bold"),
                  command=self.guardar_drive_slots).pack(fill="x", pady=10)

        # --- FILE SECTION ---
        tk.Label(content, text="ALMACENAMIENTO DE ARCHIVO (UNICO)", fg="white", bg="black", font=("Consolas", 10, "bold")).pack(anchor="w", pady=(20, 10))
        
        self.lbl_file_status = tk.Label(content, text="Verificando...", fg="#888", bg="black")
        self.lbl_file_status.pack(anchor="w", padx=10)
        
        file_btns = tk.Frame(content, bg="black")
        file_btns.pack(fill="x", pady=10)
        
        tk.Button(file_btns, text=" 📤 SUBIR ARCHIVO ", bg="#222", fg=self.color_secundario, bd=0, font=("Arial", 9, "bold"),
                  command=self.subir_archivo_drive).pack(side="left", fill="x", expand=True, padx=5)
                  
        tk.Button(file_btns, text=" 📥 DESCARGAR ", bg="#222", fg="lime", bd=0, font=("Arial", 9, "bold"),
                  command=self.descargar_archivo_drive).pack(side="left", fill="x", expand=True, padx=5)

        tk.Button(file_btns, text=" 🗑 BORRAR ", bg="#330000", fg="red", bd=0, font=("Arial", 9, "bold"),
                  command=self.borrar_archivo_drive).pack(side="left", fill="x", expand=True, padx=5)

        # Load initial data
        threading.Thread(target=self.cargar_drive_slots, daemon=True).start()
        threading.Thread(target=self.verificar_archivo_drive, daemon=True).start()

    def copiar_al_portapapeles(self, texto):
        self.window.clipboard_clear()
        self.window.clipboard_append(texto)

    def cargar_drive_slots(self):
        try:
            res = requests.get(f"{SERVER_URL}/blitzo_drive/slots", params={"perfil": self.usuario_activo})
            if res.status_code == 200:
                slots = res.json()
                for i, txt in enumerate(slots):
                    if i < len(self.drive_entries):
                        self.window.after(0, lambda e=self.drive_entries[i], t=txt: [e.delete(0, tk.END), e.insert(0, t)])
        except: pass

    def guardar_drive_slots(self):
        slots = [e.get() for e in self.drive_entries]
        def enviar():
            requests.post(f"{SERVER_URL}/blitzo_drive/slots", json={"slots": slots, "perfil": self.usuario_activo})
        threading.Thread(target=enviar, daemon=True).start()

    def verificar_archivo_drive(self):
        try:
            res = requests.get(f"{SERVER_URL}/blitzo_drive/file", params={"perfil": self.usuario_activo})
            if res.status_code == 200:
                data = res.json()
                if data.get("status") == "ok":
                    self.window.after(0, lambda: self.lbl_file_status.config(text=f"ARCHIVO ACTUAL: {data['filename']}", fg="lime"))
                else:
                    self.window.after(0, lambda: self.lbl_file_status.config(text="NO HAY ARCHIVO GUARDADO", fg="#888"))
        except: pass

    def subir_archivo_drive(self):
        path = filedialog.askopenfilename()
        if not path: return
        
        self.lbl_file_status.config(text="SUBIENDO...", fg="yellow")
        
        def enviar():
            try:
                with open(path, 'rb') as f:
                    files = {'file': f}
                    data = {'perfil': self.usuario_activo}
                    requests.post(f"{SERVER_URL}/blitzo_drive/file", files=files, data=data)
                self.window.after(0, self.verificar_archivo_drive)
            except Exception as e:
                print(e)
                self.window.after(0, lambda: self.lbl_file_status.config(text="ERROR AL SUBIR", fg="red"))
        threading.Thread(target=enviar, daemon=True).start()

    def descargar_archivo_drive(self):
        # Primero verificamos nombre para sugerir
        try:
            res = requests.get(f"{SERVER_URL}/blitzo_drive/file", params={"perfil": self.usuario_activo})
            filename = "archivo_descargado"
            if res.status_code == 200 and res.json().get("status") == "ok":
                filename = res.json().get("filename")
            
            save_path = filedialog.asksaveasfilename(initialfile=filename)
            if not save_path: return
            
            def descargar():
                try:
                    r = requests.get(f"{SERVER_URL}/blitzo_drive/download", params={"perfil": self.usuario_activo}, stream=True)
                    if r.status_code == 200:
                        with open(save_path, 'wb') as f:
                            for chunk in r.iter_content(chunk_size=8192):
                                f.write(chunk)

                except: pass
            threading.Thread(target=descargar, daemon=True).start()
        except: pass

    def borrar_archivo_drive(self):
        def enviar():
            try:
                requests.post(f"{SERVER_URL}/blitzo_drive/delete_file", json={"perfil": self.usuario_activo})
                self.window.after(0, self.verificar_archivo_drive)
            except: pass
        
        self.mostrar_confirmacion_interna(
            "BORRAR ARCHIVO",
            "¿Estás seguro de eliminar el archivo del Drive?",
            lambda: threading.Thread(target=enviar, daemon=True).start()
        )

    def cargar_secuencias_data(self):
        try:
            if os.path.exists(self.SEQUENCES_FILE):
                with open(self.SEQUENCES_FILE, 'r') as f:
                    return json.load(f)
        except: pass
        return []

    def guardar_secuencias_data(self, data):
        try:
            with open(self.SEQUENCES_FILE, 'w') as f:
                json.dump(data, f)
        except: pass

    def borrar_secuencia(self, seq):
        sequences = self.cargar_secuencias_data()
        sequences = [s for s in sequences if s['nombre'] != seq['nombre']]
        self.guardar_secuencias_data(sequences)
        self.cargar_secuencias_ui()

    def ejecutar_secuencia(self, seq):
        errores = []
        for paso in seq['pasos']:
            if paso['tipo'] == 'programa':
                try:
                    if os.name == 'nt':
                        os.startfile(paso['ruta']) # Mejor para accesos directos (.lnk)
                    else:
                        subprocess.Popen(paso['ruta'])
                except Exception as e:
                    print(f"Error ejecutando {paso['ruta']}: {e}")
                    errores.append(f"{os.path.basename(paso['ruta'])}: {str(e)}")
        
        if errores:
            messagebox.showwarning("Atención", "Algunos programas no iniciaron:\n" + "\n".join(errores))

    def vista_chat_historia(self, historia_id, nombre_historia):
        """ Interfaz de Narrativa Interactiva """
        for w in self.stories_content.winfo_children(): w.destroy()
        
        # --- HEADER ---
        header = tk.Frame(self.stories_content, bg="black", pady=5)
        header.pack(fill='x')
        
        tk.Button(header, text=" < VOLVER ", bg="#222", fg="white", bd=0, font=("Consolas", 9), 
                  command=self.vista_home_historias).pack(side='left')
        
        tk.Label(header, text=f"📖 {nombre_historia.upper()}", fg=self.color_tema, bg="black", 
                 font=("Consolas", 12, "bold")).pack(side='left', padx=20)
        
        # Botón de Extras (Cargar más personajes)
        btn_extras = tk.Button(header, text=" ⚙️ EXTRAS ", bg="#222", fg=self.color_secundario, bd=0, font=("Consolas", 9),
                               command=lambda: self.menu_extras_historia(historia_id))
        btn_extras.pack(side='right')
        
        # --- CHAT DISPLAY ---
        self.story_chat_display = tk.Text(self.stories_content, bg="#0f0f0f", fg="#ddd", 
                                          font=("Georgia", 11), bd=0, padx=20, pady=20, 
                                          wrap='word', state='disabled')
        self.story_chat_display.pack(fill='both', expand=True, pady=5)
        
        # Estilos de texto
        self.story_chat_display.tag_configure("director", foreground=self.color_secundario, justify='right', rmargin=20)
        self.story_chat_display.tag_configure("narrador", foreground="#ffccaa", justify='left', lmargin1=20, lmargin2=20)
        self.story_chat_display.tag_configure("sistema", foreground="#555", justify='center')

        # --- INPUT AREA ---
        input_frame = tk.Frame(self.stories_content, bg="black", pady=5)
        input_frame.pack(fill='x')
        
        self.ent_story_input = tk.Text(input_frame, height=3, bg="#222", fg="white", 
                                       insertbackground="white", font=("Arial", 10), bd=0, padx=5, pady=5)
        self.ent_story_input.pack(side='left', fill='x', expand=True, padx=(0, 10))
        # Enviar con Ctrl+Enter
        self.ent_story_input.bind("<Control-Return>", lambda e: self.enviar_mensaje_historia(historia_id))
        
        btn_send = tk.Button(input_frame, text=" NARRA ", bg=self.color_tema, fg="black", 
                             font=("Consolas", 10, "bold"), width=10,
                             command=lambda: self.enviar_mensaje_historia(historia_id))
        btn_send.pack(side='right', fill='y')

        # Cargar historial previo si existe
        threading.Thread(target=lambda: self.cargar_historial_narrativo(historia_id), daemon=True).start()

    def cargar_historial_narrativo(self, historia_id):
        try:
            # Reutilizamos blitzo_stories para traer todas y filtrar (optimización pendiente para v2)
            res = requests.get(f"{SERVER_URL}/blitzo_stories", params={"perfil": self.usuario_activo}, timeout=5)
            if res.status_code == 200:
                historias = res.json()
                historia = next((h for h in historias if h['id'] == historia_id), None)
                if historia:
                    self.window.after(0, lambda: self.renderizar_chat_historia(historia.get('chat', [])))
        except: pass

    def renderizar_chat_historia(self, chat):
        self.story_chat_display.config(state='normal')
        self.story_chat_display.delete("1.0", "end")
        for msg in chat:
            rol = msg['rol'] # 'director' o 'narrador'
            texto = msg['texto']
            if rol == 'director':
                self.story_chat_display.insert("end", f"\n[DIRECTOR]: {texto}\n", "director")
            else:
                self.story_chat_display.insert("end", f"\n{texto}\n", "narrador")
            self.story_chat_display.insert("end", "-"*30 + "\n", "sistema")
        self.story_chat_display.config(state='disabled')
        self.story_chat_display.see("end")

    def enviar_mensaje_historia(self, historia_id):
        texto = self.ent_story_input.get("1.0", "end").strip()
        if not texto: return
        
        self.ent_story_input.delete("1.0", "end")
        
        # Feedback inmediato
        self.story_chat_display.config(state='normal')
        self.story_chat_display.insert("end", f"\n[DIRECTOR]: {texto}\n", "director")
        self.story_chat_display.insert("end", "Generando escena...\n", "sistema")
        self.story_chat_display.config(state='disabled')
        self.story_chat_display.see("end")
        
        def enviar():
            try:
                payload = {"id": historia_id, "mensaje": texto, "perfil": self.usuario_activo}
                res = requests.post(f"{SERVER_URL}/blitzo_stories/chat", json=payload, timeout=60)
                if res.status_code == 200:
                    respuesta = res.json().get("respuesta", "")
                    self.window.after(0, lambda: self.actualizar_respuesta_ia(respuesta))
                else:
                    error_msg = res.json().get("mensaje", "Error desconocido del servidor")
                    self.window.after(0, lambda: self.mostrar_error_chat(error_msg))
            except Exception as e:
                print(e)
                self.window.after(0, lambda: self.mostrar_error_chat(str(e)))
        threading.Thread(target=enviar, daemon=True).start()

    def actualizar_respuesta_ia(self, texto):
        self.story_chat_display.config(state='normal')
        # Borrar el "Generando escena..." (última línea aprox)
        self.story_chat_display.delete("end-2l", "end-1l") 
        self.story_chat_display.insert("end", f"\n{texto}\n", "narrador")
        self.story_chat_display.insert("end", "-"*30 + "\n", "sistema")
        self.story_chat_display.config(state='disabled')
        self.story_chat_display.see("end")

    def mostrar_error_chat(self, error):
        self.story_chat_display.config(state='normal')
        # Borrar el "Generando escena..."
        self.story_chat_display.delete("end-2l", "end-1l") 
        self.story_chat_display.insert("end", f"\n[ERROR]: {error}\n", "sistema")
        self.story_chat_display.insert("end", "-"*30 + "\n", "sistema")
        self.story_chat_display.config(state='disabled')
        self.story_chat_display.see("end")

    def menu_extras_historia(self, historia_id):
        """ Ventana emergente para añadir personajes o cambiar contexto """
        top = tk.Toplevel(self.window)
        top.title("EXTRAS DE HISTORIA")
        top.geometry("400x500")
        top.config(bg="#111")
        top.attributes("-topmost", True)
        
        tk.Label(top, text="AÑADIR PERSONAJES", fg=self.color_tema, bg="#111", font=("Consolas", 12, "bold")).pack(pady=10)
        
        frame_chars = tk.Frame(top, bg="#111")
        frame_chars.pack(fill='both', expand=True, padx=10)
        
        vars_extras = {}
        map_extras = {}
        
        def cargar_extras():
            try:
                # Cargar personajes
                res_c = requests.get(f"{SERVER_URL}/blitzo_characters", params={"perfil": self.usuario_activo}, timeout=5)
                chars = res_c.json() if res_c.status_code == 200 else []
                
                for char in chars:
                    var = tk.BooleanVar()
                    chk = tk.Checkbutton(frame_chars, text=char['nombre'], variable=var, bg="#111", fg="white", selectcolor=self.color_tema, anchor='w')
                    chk.pack(fill='x')
                    vars_extras[char['id']] = var
                    map_extras[char['id']] = char['nombre']
            except: pass
        
        threading.Thread(target=cargar_extras, daemon=True).start()
        
        def guardar_extras():
            nuevos = [map_extras[pid] for pid, var in vars_extras.items() if var.get()]
            if nuevos:
                payload = {"id": historia_id, "nuevos_personajes": nuevos, "perfil": self.usuario_activo}
                requests.post(f"{SERVER_URL}/blitzo_stories/update", json=payload)
            top.destroy()
            
        tk.Button(top, text=" INYECTAR EN HISTORIA ", bg=self.color_secundario, fg="black", command=guardar_extras).pack(fill='x', pady=10, padx=10)

    def guardar_nota_manual(self):
        """ Envía la nota escrita manualmente al servidor """
        contenido = self.ent_nota.get().strip()
        if not contenido: return
        
        def enviar():
            try:
                payload = {"contenido": contenido, "perfil": self.usuario_activo}
                requests.post(f"{SERVER_URL}/blitzo_keep", json=payload, timeout=5)
                self.window.after(0, lambda: self.ent_nota.delete(0, 'end'))
                self.window.after(0, self.refrescar_notas)
            except Exception as e: print(f"Error nota manual: {e}")
        threading.Thread(target=enviar, daemon=True).start()

    def setup_calendar_tab(self):
        self.setup_calendario_visual() 

    def setup_music_tab(self):
        # Limpiar pestaña
        self.menu_cancion = None
        
        for w in self.tab_music.winfo_children(): w.destroy()

        # --- NAVEGACIÓN SUPERIOR (SUB-PESTAÑAS) ---
        nav_frame = tk.Frame(self.tab_music, bg="black", pady=0)
        nav_frame.pack(fill='x', side='top')
        
        self.btn_view_player = tk.Button(nav_frame, text=" 🎧 REPRODUCTOR ", 
                                         font=("Consolas", 10, "bold"), bd=0, 
                                         command=lambda: self.cambiar_vista_musica("player"))
        self.btn_view_player.pack(side='left', fill='x', expand=True)
        
        self.btn_view_lists = tk.Button(nav_frame, text=" 📜 GESTOR DE LISTAS ", 
                                        font=("Consolas", 10, "bold"), bd=0, 
                                        command=lambda: self.cambiar_vista_musica("lists"))
        self.btn_view_lists.pack(side='left', fill='x', expand=True)

        # Línea separadora de color
        self.sep_nav = tk.Frame(self.tab_music, bg=self.color_tema, height=2)
        self.sep_nav.pack(fill='x')

        # Contenedor principal dinámico
        self.music_content_area = tk.Frame(self.tab_music, bg="black")
        self.music_content_area.pack(fill='both', expand=True)
        
        # Iniciar en vista reproductor por defecto
        self.cambiar_vista_musica("player")

    def cambiar_vista_musica(self, vista):
        # Actualizar estilos de botones
        active_style = {"bg": "#1a1a1a", "fg": self.color_tema}
        inactive_style = {"bg": "black", "fg": "#555"}
        
        if vista == "player":
            self.btn_view_player.config(**active_style)
            self.btn_view_lists.config(**inactive_style)
            
            self.render_music_player_view()

            # Si volvemos a la pestaña del reproductor y hay una canción sonando,
            # debemos asegurarnos de que la UI (carátula, títulos) se actualice
            # para reflejar el estado actual, ya que los widgets se acaban de recrear.
            if self.is_playing:
                self.window.after(50, self._update_player_ui_on_song_change)

        else:
            self.btn_view_player.config(**inactive_style)
            self.btn_view_lists.config(**active_style)
            self.render_playlist_manager_view()

    def render_playlist_manager_view(self):
        for w in self.music_content_area.winfo_children(): w.destroy()
        
        # Layout: 2 Columnas (Lista de Playlists | Contenido de la Playlist)
        paned = tk.Frame(self.music_content_area, bg="black")
        paned.pack(fill='both', expand=True, padx=20, pady=20)
        
        # --- COLUMNA IZQUIERDA: TUS LISTAS ---
        left_col = tk.Frame(paned, bg="black", width=250)
        left_col.pack(side='left', fill='y', padx=(0, 10))
        left_col.pack_propagate(False)
        
        tk.Label(left_col, text="TUS PLAYLISTS", fg=self.color_secundario, bg="black", font=("Consolas", 12, "bold")).pack(anchor='w')
        
        # Lista de nombres
        self.lb_playlists = tk.Listbox(left_col, bg="#111", fg="white", selectbackground=self.color_tema, selectforeground="black",
                                       bd=0, font=("Arial", 10), highlightthickness=1, highlightbackground="#333")
        self.lb_playlists.pack(fill='both', expand=True, pady=10)
        self.lb_playlists.bind("<<ListboxSelect>>", self.on_select_playlist_manager)
        
        # Botones gestión listas
        btn_frame_l = tk.Frame(left_col, bg="black")
        btn_frame_l.pack(fill='x')
        tk.Button(btn_frame_l, text=" + NUEVA ", bg="#222", fg="white", bd=0, font=("Arial", 9, "bold"),
                  command=self.crear_playlist_ui).pack(side='left', fill='x', expand=True, padx=1)
        tk.Button(btn_frame_l, text=" - BORRAR ", bg="#330000", fg="red", bd=0, font=("Arial", 9, "bold"),
                  command=self.borrar_playlist_ui).pack(side='left', fill='x', expand=True, padx=1)

        # --- COLUMNA DERECHA: CONTENIDO (Canvas for cards) ---
        right_col = tk.Frame(paned, bg="black")
        right_col.pack(side='left', fill='both', expand=True)
        
        self.lbl_pl_editor_title = tk.Label(right_col, text="SELECCIONA UNA LISTA", fg=self.color_tema, bg="black", font=("Consolas", 12, "bold"))
        self.lbl_pl_editor_title.pack(anchor='w')
        
        # --- Canvas for scrollable song cards ---
        canvas_container = tk.Frame(right_col, bg="black")
        canvas_container.pack(fill='both', expand=True, pady=10)

        self.canvas_pl_songs = tk.Canvas(canvas_container, bg="#0f0f0f", highlightthickness=0)
        scrollbar_pl = ttk.Scrollbar(canvas_container, orient="vertical", command=self.canvas_pl_songs.yview, style="Music.Vertical.TScrollbar")
        self.canvas_pl_songs.configure(yscrollcommand=scrollbar_pl.set)
        
        scrollbar_pl.pack(side="right", fill="y")
        self.canvas_pl_songs.pack(side="left", fill="both", expand=True)
        
        self.frame_pl_song_cards = tk.Frame(self.canvas_pl_songs, bg="#0f0f0f")
        self.canvas_pl_songs_window_id = self.canvas_pl_songs.create_window((0, 0), window=self.frame_pl_song_cards, anchor="nw")
        
        self.frame_pl_song_cards.bind("<Configure>", lambda e: self.canvas_pl_songs.configure(scrollregion=self.canvas_pl_songs.bbox("all")))
        self.canvas_pl_songs.bind("<Configure>", lambda e: self.canvas_pl_songs.itemconfig(self.canvas_pl_songs_window_id, width=e.width))
        
        # Botones de edición de contenido
        self.frame_pl_controls = tk.Frame(right_col, bg="black", pady=10)
        self.frame_pl_controls.pack(fill='x', side='bottom')
        
        tk.Button(self.frame_pl_controls, text=" ▶ CARGAR EN REPRODUCTOR ", bg=self.color_tema, fg="black", bd=0, font=("Arial", 9, "bold"),
                  command=self.cargar_playlist_al_player).pack(side='right', padx=10)

        self.cargar_lista_playlists_ui()

        tk.Button(self.frame_pl_controls, text=" ➕ AÑADIR CANCIONES ", command=self.vista_añadir_canciones, bg=self.color_secundario, fg="black", bd=0, font=("Arial", 9, "bold")).pack(side='right', padx=10)

    def render_music_player_view(self):
        for w in self.music_content_area.winfo_children(): w.destroy()

        # --- CONTROLES SUPERIORES ---
        top_frame = tk.Frame(self.music_content_area, bg="black", pady=10)
        top_frame.pack(fill='x', padx=20)

        # --- BARRA DE FILTRO ACTIVO (se empaqueta dinámicamente) ---
        self.frame_filtro_activo = tk.Frame(self.music_content_area, bg=self.color_tema)

        tk.Button(top_frame, text=" 📂 CARPETA ", bg="#222", fg=self.color_secundario, 
                  font=("Consolas", 10, "bold"), bd=1, relief="solid", 
                  command=self.importar_musica).pack(side='left')

        tk.Button(top_frame, text=" 🎵 ARCHIVOS ", bg="#222", fg=self.color_secundario, 
                  font=("Consolas", 10, "bold"), bd=1, relief="solid",
                  command=self.importar_archivos).pack(side='left', padx=5)

        # --- FILTRO ARTISTA ---
        tk.Label(top_frame, text=" AUTOR:", fg="#666", bg="black", font=("Arial", 8)).pack(side='left', padx=(15, 0))
        
        # Estilo personalizado para el Combobox
        self.combo_artistas = ttk.Combobox(top_frame, state="readonly", font=("Consolas", 9), width=20)
        self.combo_artistas.set("TODOS")
        self.combo_artistas.bind("<<ComboboxSelected>>", self.aplicar_filtro_artista)
        self.combo_artistas.pack(side='left', padx=5)
        # Intentar poblar si ya hay datos
        self.actualizar_combo_artistas()

        self.lbl_cancion_actual = tk.Label(top_frame, text="CARGANDO...", 
                                           fg=self.color_secundario, bg="black", font=("Arial", 10, "bold"))
        self.lbl_cancion_actual.pack(side='left', padx=20)
        
        # --- BARRA DE BÚSQUEDA (Soporte Diéresis/Acentos) ---
        search_frame = tk.Frame(top_frame, bg="#1a1a1a", padx=5, pady=2)
        search_frame.pack(side='right')
        
        self.search_timer = None
        tk.Label(search_frame, text="🔍", bg="#1a1a1a", fg="#555").pack(side='left')
        
        self.ent_search_music = tk.Entry(search_frame, bg="#1a1a1a", fg="white", 
                                         insertbackground=self.color_tema, bd=0, 
                                         font=("Consolas", 10), width=25)
        self.ent_search_music.pack(side='left', padx=5)
        self.ent_search_music.bind("<KeyRelease>", self.filtrar_musica)
        
        # BARRA DE PROGRESO DE IMPORTACIÓN
        self.canvas_import = tk.Canvas(top_frame, bg="black", height=12, width=200,
                                         highlightthickness=1, highlightbackground=self.color_tema, 
                                         highlightcolor=self.color_tema)

        # --- ÁREA PRINCIPAL (SPLIT) ---
        main_area = tk.Frame(self.music_content_area, bg="black")
        main_area.pack(fill='both', expand=True, padx=20, pady=5)

        # IZQUIERDA: CONTENEDOR REPRODUCTOR (Título + Video + Tiempo)
        self.player_container = tk.Frame(main_area, bg="black")
        self.player_container.pack(side='left', fill='y', padx=(0, 10))

        # Info Arriba (Título y Autor)
        self.lbl_player_info = tk.Label(self.player_container, text="SIN REPRODUCCIÓN", fg="white", bg="black", 
                                      font=("Consolas", 10, "bold"), wraplength=450, justify="center")
        self.lbl_player_info.pack(side='top', fill='x', pady=(0, 5))

        # Frame del video
        self.frame_visual_player = tk.Frame(self.player_container, bg="black", width=480, height=270, 
                                          bd=1, relief="solid", highlightbackground="#333", highlightthickness=1)
        self.frame_visual_player.pack(side='top')
        self.frame_visual_player.pack_propagate(False) 

        self.lbl_cover_art = tk.Label(self.frame_visual_player, bg="black")
        self.lbl_cover_art.pack(fill='both', expand=True)
        
        # Cargar logo por defecto
        try:
            img = Image.open(resource_path("logo.png"))
            img.thumbnail((300, 300))
            self.img_default_cover = ImageTk.PhotoImage(img)
            self.lbl_cover_art.config(image=self.img_default_cover)
        except: pass

        # Duración Abajo
        self.lbl_player_time = tk.Label(self.player_container, text="--:-- / --:--", fg="#888", bg="black", font=("Consolas", 10))
        self.lbl_player_time.pack(side='top', fill='x', pady=(5, 0))
        
        # DERECHA: LISTA DE CANCIONES
        list_frame = tk.Frame(main_area, bg="#0f0f0f", bd=1, relief="solid")
        list_frame.pack(side='right', fill='both', expand=True)
        
        # --- SCROLLBAR PERSONALIZADA ---
        style = ttk.Style()
        style.configure("Music.Vertical.TScrollbar", 
                        background=self.color_tema, 
                        troughcolor="#0f0f0f", 
                        bordercolor="#0f0f0f", 
                        arrowcolor=self.color_tema)
        style.map("Music.Vertical.TScrollbar", 
                  background=[('active', self.color_secundario)])

        self.canvas_music = tk.Canvas(list_frame, bg="#0f0f0f", bd=0, highlightthickness=0)
        
        scrollbar_music = ttk.Scrollbar(list_frame, orient="vertical", command=self.canvas_music.yview, style="Music.Vertical.TScrollbar")
        self.canvas_music.configure(yscrollcommand=scrollbar_music.set)
        
        scrollbar_music.pack(side="right", fill="y")

        self.frame_music_list = tk.Frame(self.canvas_music, bg="#0f0f0f")
        
        self.frame_music_list.bind("<Configure>", lambda e: self.canvas_music.configure(scrollregion=self.canvas_music.bbox("all")))
        self.window_music_id = self.canvas_music.create_window((0, 0), window=self.frame_music_list, anchor="nw")
        self.canvas_music.bind("<Configure>", lambda e: self.canvas_music.itemconfig(self.window_music_id, width=e.width))

        self.canvas_music.pack(side="left", fill="both", expand=True)
        
        # SCROLL MÁGICO: Rueda del ratón en cualquier parte
        def _on_mousewheel(event):
            self.canvas_music.yview_scroll(int(-1*(event.delta/120)), "units")
        
        # Función recursiva para vincular scroll a todo
        def bind_recursive(w):
            w.bind("<MouseWheel>", _on_mousewheel)
            for child in w.winfo_children():
                bind_recursive(child)
        
        bind_recursive(list_frame)

        # --- CONTROLES DE REPRODUCCIÓN ---
        self._create_playback_controls(self.music_content_area)
        
        # Renderizar la lista de canciones actual
        self.render_music_list()
        
        if not self.playlist_data:
            self.cargar_biblioteca_local()
        
        # --- INICIAR SINCRONIZACIÓN CON LA NUBE ---
        threading.Thread(target=self.sincronizar_musica_servidor, daemon=True).start()

    def _create_playback_controls(self, parent):
        controls_frame = tk.Frame(parent, bg="black", pady=15)
        controls_frame.pack(fill='x')

        self.canvas_progreso = tk.Canvas(controls_frame, bg="black", height=12, 
                                         highlightthickness=1, highlightbackground=self.color_tema, 
                                         highlightcolor=self.color_tema, cursor="hand2")
        self.canvas_progreso.pack(fill='x', padx=20, pady=(0, 10))
        
        self.canvas_progreso.bind("<Button-1>", self.on_seek_click)
        self.canvas_progreso.bind("<B1-Motion>", self.on_seek_drag)
        self.canvas_progreso.bind("<ButtonRelease-1>", self.on_seek_release)

        btn_style = {"bg": "#222", "fg": "white", "font": ("Consolas", 12, "bold"), "bd": 0, "width": 5}
        
        tk.Button(controls_frame, text=" 🔀 ", **btn_style, command=self.mezclar_lista).pack(side='left', padx=5)
        tk.Button(controls_frame, text=" ⏮ ", **btn_style, command=self.prev_song).pack(side='left', padx=5)
        self.btn_play = tk.Button(controls_frame, text=" ▶ ", **btn_style, command=self.play_pause_music)
        self.btn_play.pack(side='left', padx=5)
        tk.Button(controls_frame, text=" ⏭ ", **btn_style, command=self.next_song).pack(side='left', padx=5)
        
        self.btn_loop = tk.Button(controls_frame, text=" 🔁 ", **btn_style, command=self.toggle_loop)
        self.btn_loop.pack(side='left', padx=5)

    def mostrar_dialogo_input(self, titulo, prompt, callback):
        top = tk.Toplevel(self.window)
        top.title(titulo)
        top.config(bg="#111", padx=20, pady=20)
        top.transient(self.window)
        top.grab_set()
        top.resizable(False, False)

        # Centrar
        win_x = self.window.winfo_x(); win_y = self.window.winfo_y()
        win_w = self.window.winfo_width(); win_h = self.window.winfo_height()
        top_w, top_h = 400, 150
        x = win_x + (win_w // 2) - (top_w // 2)
        y = win_y + (win_h // 2) - (top_h // 2)
        top.geometry(f"{top_w}x{top_h}+{x}+{y}")

        tk.Label(top, text=prompt, fg="white", bg="#111", font=("Arial", 10)).pack(anchor='w')
        
        ent = tk.Entry(top, bg="#222", fg="white", insertbackground=self.color_tema, font=("Consolas", 12), bd=0)
        ent.pack(fill='x', pady=10, ipady=5); ent.focus_set()

        def on_confirm(event=None):
            if valor := ent.get().strip(): callback(valor)
            top.destroy()

        ent.bind("<Return>", on_confirm)

        btn_frame = tk.Frame(top, bg="#111")
        btn_frame.pack(fill='x', pady=10)
        
        tk.Button(btn_frame, text=" GUARDAR ", bg=self.color_tema, fg="black", font=("Arial", 9, "bold"), command=on_confirm).pack(side='left', expand=True, padx=5)
        tk.Button(btn_frame, text=" CANCELAR ", bg="#333", fg="white", font=("Arial", 9), command=top.destroy).pack(side='right', expand=True, padx=5)
    
    # --- LÓGICA DE PLAYLISTS ---
    def cargar_playlists_guardadas(self):
        # 1. Carga local inicial (rápida)
        try:
            if os.path.exists(self.PLAYLISTS_FILE):
                with open(self.PLAYLISTS_FILE, 'r', encoding='utf-8') as f:
                    self.playlists = json.load(f)
        except: self.playlists = {}

        # 2. Sincronización con el servidor (Segundo plano)
        def sync_server():
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_music/playlists", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    server_data = res.json()
                    if server_data:
                        self.playlists = server_data
                        # Actualizar caché local
                        with open(self.PLAYLISTS_FILE, 'w', encoding='utf-8') as f:
                            json.dump(self.playlists, f, ensure_ascii=False, indent=2)
                        
                        # Si la UI de playlists está visible, refrescarla
                        if hasattr(self, 'lb_playlists') and self.lb_playlists.winfo_exists():
                            self.window.after(0, self.cargar_lista_playlists_ui)
            except Exception as e:
                print(f"[ERROR SYNC PLAYLISTS]: {e}")
        threading.Thread(target=sync_server, daemon=True).start()

    def guardar_playlists_disk(self):
        # Guardado local
        try:
            with open(self.PLAYLISTS_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.playlists, f, ensure_ascii=False, indent=2)
        except: pass

        # Guardado en servidor (Nube)
        def enviar_nube():
            try:
                requests.post(f"{SERVER_URL}/blitzo_music/playlists", 
                              json={"perfil": self.usuario_activo, "playlists": self.playlists}, timeout=5)
            except Exception as e:
                print(f"[ERROR SAVE PLAYLISTS]: {e}")
        threading.Thread(target=enviar_nube, daemon=True).start()

    def cargar_lista_playlists_ui(self):
        self.lb_playlists.delete(0, tk.END)
        for nombre in self.playlists.keys():
            self.lb_playlists.insert(tk.END, nombre)

    def on_select_playlist_manager(self, event):
        sel = self.lb_playlists.curselection()
        if not sel: return
        nombre = self.lb_playlists.get(sel[0])
        self.lbl_pl_editor_title.config(text=f"EDITANDO: {nombre}")
        self.playlist_activa_editor = nombre
        
        for w in self.frame_pl_song_cards.winfo_children(): w.destroy()
        
        items = self.playlists.get(nombre, [])
        
        for i, item in enumerate(items):
            song_data = None
            if isinstance(item, dict): # Nuevo formato universal
                # Buscar coincidencia en biblioteca local por Título y Artista
                song_data = next((s for s in self.full_library_data 
                                  if s['title'] == item.get('title') and s['artist'] == item.get('artist')), None)
                # Si no está (ej: canción del celular no descargada), mostrar placeholder
                if not song_data:
                    song_data = {'title': item.get('title', '???'), 'artist': item.get('artist', 'Unknown'), 'cover_img': None, 'path': None}
            else: # Formato antiguo (Ruta directa) - Compatibilidad hacia atrás
                song_data = next((s for s in self.full_library_data if s['path'] == item), None)
            
            if song_data:
                self._create_playlist_song_card(self.frame_pl_song_cards, song_data, i)

    def _create_playlist_song_card(self, parent, song, index):
        card = tk.Frame(parent, bg="#1a1a1a", bd=0, highlightbackground="#333", highlightthickness=1)
        card.pack(fill='x', pady=2, padx=5)

        # Cover
        if song.get('cover_img'):
            tk.Label(card, image=song['cover_img'], bg="#1a1a1a").pack(side='left', padx=5, pady=5)

        # Info
        info_frame = tk.Frame(card, bg="#1a1a1a")
        info_frame.pack(side='left', fill='x', expand=True, padx=5)
        tk.Label(info_frame, text=song['title'], fg="white", bg="#1a1a1a", anchor='w', font=("Consolas", 10, "bold")).pack(fill='x')
        tk.Label(info_frame, text=song['artist'], fg="#888", bg="#1a1a1a", anchor='w', font=("Arial", 9)).pack(fill='x')

        # Controls
        controls_frame = tk.Frame(card, bg="#1a1a1a")
        controls_frame.pack(side='right', padx=5)

        tk.Button(controls_frame, text="🗑", bg="#330000", fg="red", bd=0, command=lambda: self.quitar_cancion_playlist(index)).pack(pady=2)
        
        move_frame = tk.Frame(controls_frame, bg="#1a1a1a")
        move_frame.pack()
        tk.Button(move_frame, text="▲", bg="#222", fg="white", bd=0, command=lambda: self._move_song_in_playlist(index, -1)).pack(side='left')
        tk.Button(move_frame, text="▼", bg="#222", fg="white", bd=0, command=lambda: self._move_song_in_playlist(index, 1)).pack(side='left')

    def _move_song_in_playlist(self, index, direction):
        if not hasattr(self, 'playlist_activa_editor'): return
        
        lista = self.playlists[self.playlist_activa_editor]
        
        # Mover hacia arriba
        if direction == -1 and index > 0:
            lista[index], lista[index - 1] = lista[index - 1], lista[index]
        # Mover hacia abajo
        elif direction == 1 and index < len(lista) - 1:
            lista[index], lista[index + 1] = lista[index + 1], lista[index]
        else:
            return # No se puede mover

        self.guardar_playlists_disk()
        self.on_select_playlist_manager(None) # Recargar la vista

    def crear_playlist_ui(self):
        def _crear(nombre):
            if nombre and nombre not in self.playlists:
                self.playlists[nombre] = []
                self.guardar_playlists_disk()
                self.cargar_lista_playlists_ui()
        self.mostrar_dialogo_input("Nueva Playlist", "Nombre de la lista:", _crear)

    def borrar_playlist_ui(self):
        sel = self.lb_playlists.curselection()
        if not sel: return
        nombre = self.lb_playlists.get(sel[0])
        if messagebox.askyesno("Confirmar", f"¿Borrar lista '{nombre}'?"):
            del self.playlists[nombre]
            self.guardar_playlists_disk()
            self.cargar_lista_playlists_ui()
            if hasattr(self, 'frame_pl_song_cards'):
                for w in self.frame_pl_song_cards.winfo_children():
                    w.destroy()
            self.lbl_pl_editor_title.config(text="SELECCIONA UNA LISTA")

    def quitar_cancion_playlist(self, index):
        if not hasattr(self, 'playlist_activa_editor'): return
        del self.playlists[self.playlist_activa_editor][index]
        self.guardar_playlists_disk()
        self.on_select_playlist_manager(None) # Recargar vista

    def vista_añadir_canciones(self):
        if not hasattr(self, 'playlist_activa_editor'):
            messagebox.showwarning("Atención", "Selecciona una lista para añadirle canciones.")
            return

        top = tk.Toplevel(self.window)
        top.title(f"Añadir a: {self.playlist_activa_editor}")
        top.geometry("600x700")
        top.config(bg="black")
        top.transient(self.window)
        top.grab_set()

        # Search bar
        search_frame = tk.Frame(top, bg="black", pady=5)
        search_frame.pack(fill='x', padx=10)
        ent_search = tk.Entry(search_frame, bg="#222", fg="white", insertbackground=self.color_tema)
        ent_search.pack(fill='x')

        # Canvas for scrollable list
        canvas = tk.Canvas(top, bg="black", highlightthickness=0)
        scrollbar = tk.Scrollbar(top, orient="vertical", command=canvas.yview)
        scroll_frame = tk.Frame(canvas, bg="black")
        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True, padx=10)
        scrollbar.pack(side="right", fill="y")

        check_vars = {} # To store BooleanVar for each song path

        def toggle_check(path):
            if path in check_vars:
                var = check_vars[path]
                var.set(not var.get())

        def render_song_list(query=""):
            for w in scroll_frame.winfo_children(): w.destroy()
            check_vars.clear()
            query_norm = self.normalize_text(query)
            
            # Preparamos sets de firmas para verificación rápida (dict: titulo+artista, str: ruta antigua)
            existing_signatures = set()
            existing_paths = set()
            
            for item in self.playlists[self.playlist_activa_editor]:
                if isinstance(item, dict):
                    existing_signatures.add((item.get('title'), item.get('artist')))
                else:
                    existing_paths.add(item)

            for song in self.full_library_data:
                # Verificar si ya existe usando ruta (viejo) o firma (nuevo)
                if song['path'] in existing_paths:
                    continue
                if (song['title'], song['artist']) in existing_signatures:
                    continue

                title_norm = self.normalize_text(song['title'])
                artist_norm = self.normalize_text(song['artist'])
                if not query or query_norm in title_norm or query_norm in artist_norm:
                    card = tk.Frame(scroll_frame, bg="#111", pady=2, padx=5)
                    card.pack(fill='x', pady=1)
                    
                    var = tk.BooleanVar(master=top)
                    check_vars[song['path']] = var
                    
                    chk = tk.Checkbutton(card, variable=var, bg="#111", activebackground="#111", selectcolor=self.color_tema, cursor="hand2")
                    chk.pack(side='left')
                    
                    if song.get('cover_img'):
                        tk.Label(card, image=song['cover_img'], bg="#111").pack(side='left')
                    
                    info_frame = tk.Frame(card, bg="#111")
                    info_frame.pack(side='left', fill='x', expand=True, padx=5)
                    tk.Label(info_frame, text=song['title'], fg="white", bg="#111", anchor='w').pack(fill='x')
                    tk.Label(info_frame, text=song['artist'], fg="#888", bg="#111", anchor='w').pack(fill='x')
                    
                    # Hacer clicable toda la fila para facilitar selección
                    bind_cmd = lambda e, p=song['path']: toggle_check(p)
                    card.bind("<Button-1>", bind_cmd)
                    info_frame.bind("<Button-1>", bind_cmd)
                    for child in info_frame.winfo_children():
                        child.bind("<Button-1>", bind_cmd)

        search_timer = None
        def on_search(event):
            nonlocal search_timer
            if search_timer: top.after_cancel(search_timer)
            search_timer = top.after(300, lambda: render_song_list(ent_search.get()))
        
        ent_search.bind("<KeyRelease>", on_search)

        btn_frame = tk.Frame(top, bg="black", pady=10)
        btn_frame.pack(fill='x', side='bottom', padx=10)

        def add_selected():
            selected_paths = [path for path, var in check_vars.items() if var.get()]
            if selected_paths:
                nuevos_items = []
                for path in selected_paths:
                    song = next((s for s in self.full_library_data if s['path'] == path), None)
                    if song:
                        nuevos_items.append({"title": song['title'], "artist": song['artist']})
                
                if nuevos_items:
                    self.playlists[self.playlist_activa_editor].extend(nuevos_items)
                    self.guardar_playlists_disk()
                    self.on_select_playlist_manager(None)
                    top.destroy()
                else:
                    top.destroy()
            else:
                messagebox.showwarning("Atención", "No seleccionaste ninguna canción.")

        tk.Button(btn_frame, text="AÑADIR SELECCIONADOS", bg=self.color_tema, fg="black", command=add_selected).pack(fill='x')

        render_song_list()

    def cargar_playlist_al_player(self):
        if not hasattr(self, 'playlist_activa_editor'): return
        nombre = self.playlist_activa_editor
        items = self.playlists.get(nombre, [])
        
        nuevas_canciones = []
        
        for item in items:
            match = None
            if isinstance(item, dict):
                # Buscar canción local que coincida en nombre y autor
                match = next((s for s in self.full_library_data 
                              if s['title'] == item.get('title') and s['artist'] == item.get('artist')), None)
            else:
                # Fallback para listas viejas (ruta)
                match = next((s for s in self.full_library_data if s['path'] == item), None)
            
            if match: nuevas_canciones.append(match)
        
        if nuevas_canciones:
            self.playlist_data = nuevas_canciones
            self.active_playlist_name = nombre # Guardar el contexto de la lista
            self.cambiar_vista_musica("player")
            self.window.update_idletasks() # Forzar actualización de UI para evitar carátulas de 1px
            self.window.after(100, lambda: self.reproducir_seleccion(0))

    def limpiar_filtro_artista(self):
        self.combo_artistas.set("TODOS")
        self.active_playlist_name = None # Salir del modo playlist
        self.aplicar_filtro_artista()

    def aplicar_filtro_artista(self, event=None):
        if not hasattr(self, 'combo_artistas'): return
        seleccion = self.combo_artistas.get()
        self.ent_search_music.delete(0, tk.END)
        
        # Limpiar la barra de filtro anterior
        for w in self.frame_filtro_activo.winfo_children(): w.destroy()
        self.frame_filtro_activo.pack_forget()
        
        if "LISTA:" in seleccion:
            self.lbl_cancion_actual.config(text=f"REPRODUCIENDO: {seleccion.replace('LISTA: ', '').strip()}")
            return
            
        if seleccion == "TODOS":
            self.playlist_data = list(self.full_library_data)
            self.active_playlist_name = None # Salir del modo playlist
            self.lbl_cancion_actual.config(text=f"{len(self.playlist_data)} PISTAS EN BIBLIOTECA")
        else:
            self.playlist_data = [s for s in self.full_library_data if s['artist'] == seleccion]
            self.lbl_cancion_actual.config(text=f"{len(self.playlist_data)} PISTAS ENCONTRADAS")
            
            # --- MOSTRAR BARRA DE FILTRO ---
            self.frame_filtro_activo.pack(fill='x', padx=20, pady=(0, 5), after=self.music_content_area.winfo_children()[0])
            tk.Label(self.frame_filtro_activo, text=f"FILTRANDO POR AUTOR: {seleccion}", fg="black", bg=self.color_tema, font=("Consolas", 10, "bold")).pack(side='left', padx=10, pady=2)
            tk.Button(self.frame_filtro_activo, text=" X QUITAR ", bg="#111", fg=self.color_tema, bd=0, font=("Arial", 8, "bold"), command=self.limpiar_filtro_artista).pack(side='right', padx=5)
        
        self.library_view_data = list(self.playlist_data)
        self.current_song_index = 0
        self.render_music_list()

    def actualizar_combo_artistas(self):
        if not hasattr(self, 'combo_artistas'): return
        artistas = sorted(list(set(s['artist'] for s in self.full_library_data)))
        if "Desconocido" in artistas:
            artistas.remove("Desconocido"); artistas.append("Desconocido")
        self.combo_artistas['values'] = ["TODOS"] + artistas

    def filtrar_musica(self, event):
        if self.search_timer:
            self.window.after_cancel(self.search_timer)
        self.search_timer = self.window.after(300, self.ejecutar_filtro)

    def ejecutar_filtro(self):
        query = self.ent_search_music.get()
        query_norm = self.normalize_text(query)
        
        source_data = self.library_view_data
        
        if not query:
            self.playlist_data = list(source_data)
        else:
            self.playlist_data = [
                s for s in source_data 
                if query_norm in self.normalize_text(s['title']) or query_norm in self.normalize_text(s['artist'])
            ]
        self.render_music_list()

    def buscar_y_reproducir_local(self, query):
        """ Busca música localmente con coincidencia difusa """
        print(f"[DEBUG] Buscando en biblioteca local: '{query}'")
        if not self.playlist_data:
            # self.visor.reproducir_respuesta("No hay música cargada en la biblioteca.")
            return

        query_norm = self.normalize_text(query)
        best_ratio = 0.0
        best_index = -1
        
        for i, song in enumerate(self.playlist_data):
            # Combinamos título y artista para la búsqueda
            target = self.normalize_text(f"{song['title']} {song['artist']}")
            
            # 1. Coincidencia exacta o contenida (Prioridad alta)
            if query_norm in target:
                # Si está contenido, le damos un puntaje alto base + bonificación por longitud
                ratio = 0.8 + (len(query_norm) / len(target)) * 0.2
            else:
                # 2. Coincidencia difusa (SequenceMatcher)
                ratio = difflib.SequenceMatcher(None, query_norm, target).ratio()
            
            if ratio > best_ratio:
                best_ratio = ratio
                best_index = i
        
        # Umbral de aceptación (0.5 es razonable para fuzzy)
        if best_ratio > 0.5:
            song = self.playlist_data[best_index]
            # self.visor.reproducir_respuesta(f"Reproduciendo {song['title']}")
            self.reproducir_seleccion(best_index)
        else:
            print(f"[MUSICA] No encontré nada parecido a {query}.")

    def guardar_nota_voz(self, contenido):
        """ Guarda una nota desde comando de voz """
        print(f"[DEBUG] Guardando nota local: '{contenido}'")
        def enviar():
            try:
                payload = {"contenido": contenido, "perfil": self.usuario_activo}
                requests.post(f"{SERVER_URL}/blitzo_keep", json=payload, timeout=5)
                self.window.after(0, self.refrescar_notas)
                # self.visor.reproducir_respuesta("Nota guardada.")
            except:
                print("Error al guardar la nota.")
        threading.Thread(target=enviar, daemon=True).start()

    def guardar_evento_voz(self, mision, hora_raw, fecha_raw="hoy"):
        """ Guarda un evento desde el flujo de voz """
        now = datetime.now()
        dia = now.day
        mes = now.month
        
        print(f"[DEBUG] Interpretando fecha: '{fecha_raw}'")
        
        try:
            fecha_raw = fecha_raw.lower()
            
            # 1. Fechas relativas
            if "mañana" in fecha_raw:
                target = now + timedelta(days=1)
                dia, mes = target.day, target.month
            elif "pasado mañana" in fecha_raw:
                target = now + timedelta(days=2)
                dia, mes = target.day, target.month
            else:
                # 2. Detección de Mes
                meses = {
                    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
                    "julio": 7, "agosto": 8, "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12
                }
                
                mes_detectado = None
                # Buscamos si algún mes está en el texto
                for nombre_mes, num_mes in meses.items():
                    if nombre_mes in fecha_raw:
                        mes_detectado = num_mes
                        break
                
                # Fuzzy match si falla exacto
                if not mes_detectado:
                    palabras = fecha_raw.split()
                    for palabra in palabras:
                        matches = difflib.get_close_matches(palabra, meses.keys(), n=1, cutoff=0.8)
                        if matches:
                            mes_detectado = meses[matches[0]]
                            break
                
                # 3. Detección de Día
                dia_detectado = None
                match_digit = re.search(r"(\d{1,2})", fecha_raw)
                if match_digit:
                    dia_detectado = int(match_digit.group(1))
                else:
                    # Soporte básico para texto
                    numeros_txt = {
                        "uno": 1, "primero": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
                        "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
                        "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15,
                        "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19,
                        "veinte": 20, "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
                        "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
                        "treinta": 30, "treinta y uno": 31
                    }
                    for txt, num in numeros_txt.items():
                        if txt in fecha_raw:
                            dia_detectado = num
                            break
                
                # 4. Consolidación
                if mes_detectado and dia_detectado:
                    mes = mes_detectado
                    dia = dia_detectado
                elif dia_detectado and not mes_detectado:
                    # Solo día: decidir si es este mes o el siguiente
                    if dia_detectado < now.day:
                        # Si el día ya pasó, asumimos próximo mes
                        if mes == 12: mes = 1
                        else: mes += 1
                    dia = dia_detectado
                elif mes_detectado and not dia_detectado:
                    # Solo mes: asumimos día 1
                    mes = mes_detectado
                    dia = 1

        except Exception as e:
            print(f"[ERROR FECHA]: {e}")

        fecha = f"{dia}/{mes}"
        
        # Limpieza básica de hora
        hora = "12:00"
        try:
            h_text = hora_raw.lower().replace("a las", "").replace("las", "").strip()
            match = re.search(r"(\d{1,2})", h_text)
            if match:
                h = int(match.group(1))
                m = 0 # Por defecto en punto si no se especifica
                
                if "tarde" in h_text or "noche" in h_text:
                    if h < 12: h += 12
                elif "mañana" in h_text or "madrugada" in h_text:
                    if h == 12: h = 0
                
                # Intentar buscar minutos si existen (ej: 4:30 o 4 y media)
                match_min = re.search(r"(\d{1,2})[:\s](\d{1,2})", h_text)
                if match_min:
                    h = int(match_min.group(1))
                    m = int(match_min.group(2))
                elif "media" in h_text:
                    m = 30
                elif "cuarto" in h_text:
                    m = 15
                
                hora = f"{h:02}:{m:02}"
        except: pass
        
        def enviar():
            try:
                payload = {
                    "mision": mision, 
                    "fecha": fecha, 
                    "hora": hora, 
                    "dia": dia, 
                    "mes": mes,
                    "perfil": self.usuario_activo
                }
                res = requests.post(f"{SERVER_URL}/blitzo_calendar", json=payload, timeout=10)
                if res.status_code == 200:
                    self.window.after(0, self.actualizar_cliente_completo)
                    # self.visor.reproducir_respuesta(f"Evento {mision} agendado para el {dia} de {mes} a las {hora}.")
            except Exception as e:
                print("Error al guardar el evento.")
        threading.Thread(target=enviar, daemon=True).start()

    def normalize_text(self, text):
        """ Elimina diéresis y acentos para búsqueda (Mägo -> Mago) """
        return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn').lower()

    def render_music_list(self):
        for w in self.frame_music_list.winfo_children(): w.destroy()
        for idx, song in enumerate(self.playlist_data):
            self.crear_tarjeta_cancion(song, idx)

    def sincronizar_musica_servidor(self):
        """ Sincronización INTELIGENTE: Descarga, Sube y Borra (Sincronización total) """
        try:
            perfil = self.usuario_activo
            server_url = SERVER_URL
            # Archivo de manifiesto para rastrear el estado anterior del servidor
            manifest_path = os.path.join(get_user_data_dir(), f"music_manifest_{perfil}.json")

            # --- BANDERAS PARA OCULTAR VENTANAS DE CONSOLA EN WINDOWS ---
            creation_flags = 0
            if os.name == 'nt':
                creation_flags = subprocess.CREATE_NO_WINDOW

            # 1. Obtener lista del servidor
            res = requests.get(f"{server_url}/blitzo_music/list", params={"perfil": perfil})
            if res.status_code == 200:
                remotos = res.json()
                if not os.path.exists(self.MUSIC_LIB_DIR): os.makedirs(self.MUSIC_LIB_DIR)
                locales = os.listdir(self.MUSIC_LIB_DIR)
                
                # Cargar estado anterior del servidor (si existe)
                previous_remotes = []
                if os.path.exists(manifest_path):
                    try:
                        with open(manifest_path, 'r') as f:
                            previous_remotes = json.load(f)
                    except: pass

                # --- A) DETECCIÓN DE BORRADOS REMOTOS ---
                # Si estaba antes en el server, lo tengo local, pero YA NO está en el server -> Borrar local
                for f in previous_remotes:
                    # Filtramos solo audio/video para no borrar cosas raras
                    if f.lower().endswith(('.mp3', '.wav', '.ogg', '.m4a', '.mp4')):
                        if f in locales and f not in remotos:
                            print(f"[SYNC] Borrando archivo eliminado remotamente: {f}")
                            try:
                                path_to_remove = os.path.join(self.MUSIC_LIB_DIR, f)
                                os.remove(path_to_remove)
                                # Borrar carátula asociada si existe
                                base, _ = os.path.splitext(f)
                                if os.path.exists(os.path.join(self.MUSIC_LIB_DIR, base + ".jpg")):
                                    os.remove(os.path.join(self.MUSIC_LIB_DIR, base + ".jpg"))
                                # Actualizar lista local en memoria
                                if f in locales: locales.remove(f)
                            except Exception as e:
                                print(f"Error borrando localmente {f}: {e}")

                # 2. Descargar faltantes (Server -> Cliente)
                faltantes_descarga = []
                for f in remotos:
                    if f in locales: continue # Ya lo tenemos exacto
                    
                    nombre_base, ext = os.path.splitext(f)
                    ext = ext.lower()
                    
                    # Si es un formato convertible, buscamos si ya tenemos la versión .mp3
                    if ext in ['.mp4', '.m4a']:
                        if f"{nombre_base}.mp3" in locales:
                            continue # Ya tenemos la versión traducida, no descargar.
                    
                    # Solo agregar archivos de audio/video relevantes para descargar
                    if ext in ['.mp3', '.wav', '.ogg', '.m4a', '.mp4']:
                        faltantes_descarga.append(f)
                
                # 3. Subir faltantes (Cliente -> Server)
                locales_audio = [f for f in locales if f.lower().endswith(('.mp3', '.wav', '.ogg', '.m4a', '.mp4'))]
                faltantes_subida = []
                for f in locales_audio:
                    if f in remotos: continue # Ya está en el servidor
                    
                    # Si NO está en el server y SÍ estaba en el manifiesto anterior, significa que
                    # fue borrado del server. NO lo volvemos a subir.
                    if f in previous_remotes:
                        continue

                    nombre_base, ext = os.path.splitext(f)
                    # Si tenemos el .mp3, verificar si el servidor ya tiene el original .mp4 o .m4a
                    if ext.lower() == '.mp3':
                        continue # NO SUBIR MP3 BAJO NINGUNA CIRCUNSTANCIA
                    
                    faltantes_subida.append(f)

                total_ops = len(faltantes_descarga) + len(faltantes_subida)
                if total_ops > 0:
                    self.window.after(0, lambda: self.lbl_cancion_actual.config(text=f"SINCRONIZANDO {total_ops} ARCHIVOS CON EL NÚCLEO..."))
                    
                    # A) Descargas
                    for f in faltantes_descarga:
                        try:
                            r_file = requests.get(f"{server_url}/blitzo_music/download", 
                                                params={"perfil": perfil, "filename": f}, stream=True)
                            if r_file.status_code == 200:
                                temp_path = os.path.join(self.MUSIC_LIB_DIR, "temp_" + f)
                                with open(temp_path, 'wb') as out:
                                    out.write(r_file.content)
                                
                                # --- PROCESO DE TRADUCCIÓN (COPIADO) ---
                                file = f
                                src_path = temp_path
                                filename, ext = os.path.splitext(file)
                                ext = ext.lower()
                                dest_path = ""
                                
                                try:
                                    self.extraer_portada_archivo(src_path, os.path.join(self.MUSIC_LIB_DIR, filename))
                                except Exception as e:
                                    print(f"No se pudo extraer portada de {file}: {e}")

                                if ext == '.m4a':
                                    dest_path = os.path.join(self.MUSIC_LIB_DIR, filename + ".mp3")
                                    try:
                                        cmd = [
                                            'ffmpeg', '-y', '-i', src_path, 
                                            '-map', '0:a', '-map', '0:v?', 
                                            '-c:v', 'copy', '-c:a', 'libmp3lame', '-q:a', '2', 
                                            '-map_metadata', '0', 
                                            dest_path
                                        ]
                                        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                                        self.window.after(0, lambda p=dest_path: self.agregar_cancion_incremental(p))
                                    except Exception as e:
                                        print(f"Error convirtiendo {file}: {e}")
                                
                                elif ext == '.mp4':
                                    dest_mp3 = os.path.join(self.MUSIC_LIB_DIR, filename + ".mp3")
                                    dest_jpg = os.path.join(self.MUSIC_LIB_DIR, filename + ".jpg")
                                    dest_mp4 = os.path.join(self.MUSIC_LIB_DIR, file)
                                    
                                    try:
                                        shutil.copy2(src_path, dest_mp4)
                                        cmd_audio = [
                                            'ffmpeg', '-y', '-i', src_path, 
                                            '-vn', '-c:a', 'libmp3lame', '-q:a', '2', 
                                            dest_mp3
                                        ]
                                        subprocess.run(cmd_audio, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                                        cmd_cover = [
                                            'ffmpeg', '-y', '-i', src_path, 
                                            '-ss', '00:00:01', '-vframes', '1', 
                                            dest_jpg
                                        ]
                                        subprocess.run(cmd_cover, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                                        self.window.after(0, lambda p=dest_mp3: self.agregar_cancion_incremental(p))
                                    except Exception as e:
                                        print(f"Error procesando MP4 {file}: {e}")

                                elif ext in ['.mp3', '.wav', '.ogg']:
                                    dest_path = os.path.join(self.MUSIC_LIB_DIR, file)
                                    try:
                                        shutil.copy2(src_path, dest_path)
                                        self.window.after(0, lambda p=dest_path: self.agregar_cancion_incremental(p))
                                    except: pass
                                
                                if os.path.exists(temp_path):
                                    os.remove(temp_path)
                        except: pass
                    
                    # B) Subidas
                    for f in faltantes_subida:
                        self.subir_cancion_servidor(os.path.join(self.MUSIC_LIB_DIR, f))
                    
                    self.window.after(0, lambda: self.lbl_cancion_actual.config(text="SINCRONIZACIÓN TOTAL COMPLETADA"))
                    
                    # Refrescar la lista visual si hubo cambios (borrados o descargas)
                    self.window.after(0, self.cargar_biblioteca_local)

                # 4. Actualizar Manifiesto (Guardamos el estado actual del servidor para la próxima vez)
                with open(manifest_path, 'w') as f:
                    json.dump(remotos, f)

        except Exception as e:
            print(f"Error sync musica: {e}")

    def crear_tarjeta_cancion(self, song, idx):
        # Tarjeta de canción
        card = tk.Frame(self.frame_music_list, bg="#111", bd=0, 
                        highlightbackground=self.color_tema, highlightthickness=1, padx=5, pady=5)
        card.pack(fill='x', pady=2, padx=5)
        
        # Evento de reproducción
        card.bind("<Button-1>", lambda e, i=idx: self.reproducir_seleccion(i))
        # Clic derecho para añadir a playlist
        if os.name == 'nt': card.bind("<Button-3>", lambda e, s=song: self.mostrar_menu_contextual_cancion(e, s)); 
        else: card.bind("<Button-3>", lambda e, s=song: self.mostrar_menu_contextual_cancion(e, s))
        
        # --- BOTÓN BORRAR (Derecha) ---
        btn_del = tk.Button(card, text=" 🗑 ", bg="#220000", fg="#ff4444", font=("Arial", 10, "bold"),
                            bd=0, width=4, cursor="hand2",
                            command=lambda s=song: self.confirmar_borrado_cancion(s))
        btn_del.pack(side='right', fill='y', padx=(5, 0))

        # Portada (Izquierda)
        lbl_img = None
        if song.get('cover_img'):
            lbl_img = tk.Label(card, image=song['cover_img'], bg="#111", bd=0)
            lbl_img.pack(side='left', padx=(0, 10))
            lbl_img.bind("<Button-1>", lambda e, i=idx: self.reproducir_seleccion(i))
        
        # Info (Centro - Ocupa el resto)
        info_frame = tk.Frame(card, bg="#111")
        info_frame.pack(side='left', fill='both', expand=True)
        
        lbl_title = tk.Label(info_frame, text=song['title'], fg="white", bg="#111", 
                                font=("Consolas", 11, "bold"), anchor='w')
        lbl_title.pack(fill='x')
        
        lbl_artist = tk.Label(info_frame, text=song['artist'], fg="#888", bg="#111", 
                                font=("Arial", 9), anchor='w')
        lbl_artist.pack(fill='x')
        
        # --- HOVER EFFECT ---
        def on_enter(e):
            try:
                card.config(bg="#222")
                info_frame.config(bg="#222")
                lbl_title.config(bg="#222")
                lbl_artist.config(bg="#222")
                if lbl_img: lbl_img.config(bg="#222")
            except: pass

        def on_leave(e):
            try:
                card.config(bg="#111")
                info_frame.config(bg="#111")
                lbl_title.config(bg="#111")
                lbl_artist.config(bg="#111")
                if lbl_img: lbl_img.config(bg="#111")
            except: pass

        # Vinculación recursiva de eventos (Click, Scroll y Hover)
        def bind_events(w, i):
            if w == btn_del: return
            w.bind("<Button-1>", lambda e, idx=i: self.reproducir_seleccion(idx))
            w.bind("<Button-3>", lambda e, s=song: self.mostrar_menu_contextual_cancion(e, s))
            w.bind("<MouseWheel>", lambda e: self.canvas_music.yview_scroll(int(-1*(e.delta/120)), "units"))
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)
            for child in w.winfo_children():
                bind_events(child, i)
        
        bind_events(card, idx)

    def mostrar_menu_contextual_cancion(self, event, song):
        menu = tk.Menu(self.window, tearoff=0, bg="#222", fg="white")
        menu.add_command(label=f"🎵 {song['title']}", state="disabled")
        menu.add_separator()
        
        if self.playlists:
            submenu = tk.Menu(menu, tearoff=0, bg="#333", fg="white")
            for pl_name in self.playlists:
                submenu.add_command(label=f"Añadir a {pl_name}", 
                                    command=lambda n=pl_name, s=song: self.agregar_cancion_playlist_click(n, s))
            menu.add_cascade(label="➕ Agregar a Playlist...", menu=submenu)
        else:
            menu.add_command(label="(Crea listas en el Gestor)", state="disabled")
            
        menu.tk_popup(event.x_root, event.y_root)
    
    def agregar_cancion_playlist_click(self, pl_name, song):
        if pl_name in self.playlists:
            # Guardamos Título y Artista en lugar de la ruta
            nueva_entrada = {"title": song['title'], "artist": song['artist']}
            
            # Verificar duplicados (mirando dentro de los diccionarios)
            ya_existe = False
            for item in self.playlists[pl_name]:
                if isinstance(item, dict) and item.get('title') == song['title'] and item.get('artist') == song['artist']:
                    ya_existe = True
                    break
            
            if not ya_existe:
                self.playlists[pl_name].append(nueva_entrada)
                self.guardar_playlists_disk()
                messagebox.showinfo("Playlist", f"Canción añadida a '{pl_name}'")
            else:
                messagebox.showinfo("Playlist", "La canción ya está en esa lista.")

    def confirmar_borrado_cancion(self, song):
        top = tk.Toplevel(self.window)
        top.title("CONFIRMACIÓN")
        top.geometry("400x200")
        top.config(bg="#111")
        top.attributes("-topmost", True)
        
        # Centrar en la ventana principal
        x = self.window.winfo_x() + (self.window.winfo_width() // 2) - 200
        y = self.window.winfo_y() + (self.window.winfo_height() // 2) - 100
        top.geometry(f"+{x}+{y}")
        
        tk.Label(top, text="¿ELIMINAR CANCIÓN?", fg=self.color_tema, bg="#111", font=("Consolas", 14, "bold")).pack(pady=20)
        
        titulo = song['title']
        if len(titulo) > 30: titulo = titulo[:27] + "..."
        tk.Label(top, text=f"'{titulo}'", fg="white", bg="#111", font=("Arial", 11)).pack()
        tk.Label(top, text="Se borrará permanentemente del disco.", fg="#888", bg="#111", font=("Arial", 9)).pack(pady=5)
        
        frame_btns = tk.Frame(top, bg="#111")
        frame_btns.pack(pady=20)
        
        tk.Button(frame_btns, text=" SÍ, BORRAR ", bg="#440000", fg="red", font=("Consolas", 10, "bold"),
                  bd=1, relief="flat", padx=15, pady=5,
                  command=lambda: [self.borrar_cancion_fisica(song), top.destroy()]).pack(side='left', padx=20)
        
        tk.Button(frame_btns, text=" CANCELAR ", bg="#222", fg="white", font=("Consolas", 10),
                  bd=1, relief="flat", padx=15, pady=5,
                  command=top.destroy).pack(side='right', padx=20)

    def borrar_cancion_fisica(self, song):
        try:
            path = song['path']
            filename = os.path.basename(path)

            # --- PROTOCOLO DE PURGA BILATERAL ---
            def borrar_en_servidor():
                try:
                    payload = {"perfil": self.usuario_activo, "filename": filename}
                    requests.post(f"{SERVER_URL}/blitzo_music/delete", json=payload, timeout=5)
                    print(f"[SISTEMA]: Solicitud de purga para '{filename}' enviada al núcleo.")
                except Exception as e:
                    print(f"[ERROR RED]: Falla de enlace durante la purga: {e}")
            threading.Thread(target=borrar_en_servidor, daemon=True).start()

            # Detener música si es la que se está reproduciendo
            if self.is_playing:
                try:
                    current_song = self.playlist_data[self.current_song_index]
                    if current_song['path'] == path:
                        pygame.mixer.music.stop()
                        self.is_playing = False
                        self.btn_play.config(text=" ▶ ")
                        self.lbl_cancion_actual.config(text="REPRODUCCIÓN DETENIDA")
                except: pass

            if os.path.exists(path):
                os.remove(path)
            
            # Borrar imagen asociada si existe
            base = os.path.splitext(path)[0]
            if os.path.exists(base + ".jpg"): os.remove(base + ".jpg")
            if os.path.exists(base + ".png"): os.remove(base + ".png")
            if os.path.exists(base + ".mp4"): os.remove(base + ".mp4")
            
            # Recargar
            self.cargar_biblioteca_local()
        except Exception as e:
            print(f"Error borrando: {e}")

    def dibujar_barra_import(self, current, total):
        try:
            pct = 0
            if total > 0: pct = current / total
            
            w = self.canvas_import.winfo_width()
            if w < 10: w = 200 # Fallback
            h = self.canvas_import.winfo_height()
            
            self.canvas_import.delete("all")
            fill_w = int(w * pct)
            self.canvas_import.create_rectangle(0, 0, fill_w, h, fill=self.color_tema, width=0)
        except: pass

    def subir_cancion_servidor(self, path):
        """ Sube una canción y su carátula al servidor para respaldo """
        # --- BLOQUEO DE SEGURIDAD: NO SUBIR MP3 ---
        if path.lower().endswith('.mp3'):
            return

        audio_file_obj = None
        cover_file_obj = None
        video_file_obj = None
        try:
            files_to_upload = {}
            data = {'perfil': self.usuario_activo}

            # Archivo de audio
            audio_file_obj = open(path, 'rb')
            files_to_upload['file'] = (os.path.basename(path), audio_file_obj)

            # Archivo de carátula (si existe)
            base, _ = os.path.splitext(path)
            cover_path = base + ".jpg"
            if os.path.exists(cover_path):
                cover_file_obj = open(cover_path, 'rb')
                files_to_upload['cover'] = (os.path.basename(cover_path), cover_file_obj)

            # Archivo de video (si existe y no es el mismo que estamos subiendo)
            if not path.lower().endswith('.mp4'):
                video_path = base + ".mp4"
                if os.path.exists(video_path):
                    video_file_obj = open(video_path, 'rb')
                    files_to_upload['video'] = (os.path.basename(video_path), video_file_obj)

            requests.post(f"{SERVER_URL}/blitzo_music/upload", files=files_to_upload, data=data)
        except Exception as e:
            print(f"Error subiendo canción: {e}")
        finally:
            if audio_file_obj: audio_file_obj.close()
            if cover_file_obj: cover_file_obj.close()
            if video_file_obj: video_file_obj.close()

    def importar_musica(self):
        folder = filedialog.askdirectory()
        if folder:
            self.lbl_cancion_actual.config(text="IMPORTANDO Y CONVIRTIENDO...")
            self.canvas_import.pack(side='left', padx=10) # Mostrar barra
            self.window.update()
            
            def _proceso_importacion():
                archivos = [f for f in os.listdir(folder) if f.lower().endswith(('.mp3', '.wav', '.ogg', '.m4a', '.mp4'))]

                creation_flags = 0
                if os.name == 'nt':
                    creation_flags = subprocess.CREATE_NO_WINDOW

                total = len(archivos)
                
                self.window.after(0, lambda: self.dibujar_barra_import(0, total))
                
                for i, file in enumerate(archivos):
                    src_path = os.path.join(folder, file)
                    
                    filename, ext = os.path.splitext(file)
                    ext = ext.lower()
                    dest_path = ""
                    
                    # Intentar extraer portada y guardarla como imagen separada
                    try:
                        self.extraer_portada_archivo(src_path, os.path.join(self.MUSIC_LIB_DIR, filename))
                    except Exception as e:
                        print(f"No se pudo extraer portada de {file}: {e}")

                    if ext == '.m4a':
                        # Convertir a MP3
                        dest_path = os.path.join(self.MUSIC_LIB_DIR, filename + ".mp3")
                        try:
                            # Comando ffmpeg para convertir manteniendo metadatos y cover
                            cmd = [
                                'ffmpeg', '-y', '-i', src_path, 
                                '-map', '0:a', '-map', '0:v?', 
                                '-c:v', 'copy', '-c:a', 'libmp3lame', '-q:a', '2', 
                                '-map_metadata', '0', 
                                dest_path
                            ]
                            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                            self.window.after(0, lambda p=dest_path: self.agregar_cancion_incremental(p))
                            self.subir_cancion_servidor(src_path) # SUBIDA ORIGINAL
                        except Exception as e:
                            print(f"Error convirtiendo {file}: {e}")
                    
                    elif ext == '.mp4':
                        # Convertir a MP3 y extraer portada
                        dest_mp3 = os.path.join(self.MUSIC_LIB_DIR, filename + ".mp3")
                        dest_jpg = os.path.join(self.MUSIC_LIB_DIR, filename + ".jpg")
                        dest_mp4 = os.path.join(self.MUSIC_LIB_DIR, file) # Guardar video original
                        
                        try:
                            # Copiar video original
                            shutil.copy2(src_path, dest_mp4)
                            
                            # Extraer audio
                            cmd_audio = [
                                'ffmpeg', '-y', '-i', src_path, 
                                '-vn', '-c:a', 'libmp3lame', '-q:a', '2', 
                                dest_mp3
                            ]
                            subprocess.run(cmd_audio, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                            
                            # Extraer portada (frame en 1s)
                            cmd_cover = [
                                'ffmpeg', '-y', '-i', src_path, 
                                '-ss', '00:00:01', '-vframes', '1', 
                                dest_jpg
                            ]
                            subprocess.run(cmd_cover, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                            
                            self.window.after(0, lambda p=dest_mp3: self.agregar_cancion_incremental(p))
                            self.subir_cancion_servidor(dest_mp4) # SUBIDA ORIGINAL
                        except Exception as e:
                            print(f"Error procesando MP4 {file}: {e}")

                    elif ext in ['.mp3', '.wav', '.ogg']:
                        # Copiar directo
                        dest_path = os.path.join(self.MUSIC_LIB_DIR, file)
                        try:
                            shutil.copy2(src_path, dest_path)
                            self.window.after(0, lambda p=dest_path: self.agregar_cancion_incremental(p))
                            self.subir_cancion_servidor(dest_path) # SUBIDA
                        except: pass
                    
                    # Actualizar barra
                    self.window.after(0, lambda v=i+1: self.dibujar_barra_import(v, total))
                
                # Finalizar
                self.window.after(0, lambda: self.lbl_cancion_actual.config(text="IMPORTACIÓN COMPLETADA"))
                self.window.after(3000, lambda: self.canvas_import.pack_forget()) # Ocultar barra
            
            threading.Thread(target=_proceso_importacion, daemon=True).start()

    def importar_archivos(self):
        archivos = filedialog.askopenfilenames(title="Seleccionar archivos de música", filetypes=[("Audio/Video", "*.mp3 *.wav *.ogg *.m4a *.mp4")])
        if archivos:
            self.lbl_cancion_actual.config(text="IMPORTANDO ARCHIVOS...")
            self.canvas_import.pack(side='left', padx=10) # Mostrar barra
            self.window.update()
            
            def _proceso_importacion():

                creation_flags = 0
                if os.name == 'nt':
                    creation_flags = subprocess.CREATE_NO_WINDOW

                total = len(archivos)
                self.window.after(0, lambda: self.dibujar_barra_import(0, total))
                
                for i, src_path in enumerate(archivos):
                    file = os.path.basename(src_path)
                    filename, ext = os.path.splitext(file)
                    ext = ext.lower()
                    dest_path = ""
                    
                    # Intentar extraer portada y guardarla como imagen separada
                    try:
                        self.extraer_portada_archivo(src_path, os.path.join(self.MUSIC_LIB_DIR, filename))
                    except Exception as e:
                        print(f"No se pudo extraer portada de {file}: {e}")

                    if ext == '.m4a':
                        # Convertir a MP3
                        dest_path = os.path.join(self.MUSIC_LIB_DIR, filename + ".mp3")
                        try:
                            # Comando ffmpeg para convertir manteniendo metadatos y cover
                            cmd = [
                                'ffmpeg', '-y', '-i', src_path, 
                                '-map', '0:a', '-map', '0:v?', 
                                '-c:v', 'copy', '-c:a', 'libmp3lame', '-q:a', '2', 
                                '-map_metadata', '0', 
                                dest_path
                            ]
                            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                            self.window.after(0, lambda p=dest_path: self.agregar_cancion_incremental(p))
                            self.subir_cancion_servidor(src_path) # SUBIDA ORIGINAL
                        except Exception as e:
                            print(f"Error convirtiendo {file}: {e}")
                    
                    elif ext == '.mp4':
                        # Convertir a MP3 y extraer portada
                        dest_mp3 = os.path.join(self.MUSIC_LIB_DIR, filename + ".mp3")
                        dest_jpg = os.path.join(self.MUSIC_LIB_DIR, filename + ".jpg")
                        dest_mp4 = os.path.join(self.MUSIC_LIB_DIR, file)
                        
                        try:
                            # Copiar video original
                            shutil.copy2(src_path, dest_mp4)
                            
                            # Extraer audio
                            cmd_audio = [
                                'ffmpeg', '-y', '-i', src_path, 
                                '-vn', '-c:a', 'libmp3lame', '-q:a', '2', 
                                dest_mp3
                            ]
                            subprocess.run(cmd_audio, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                            
                            # Extraer portada
                            cmd_cover = [
                                'ffmpeg', '-y', '-i', src_path, 
                                '-ss', '00:00:01', '-vframes', '1', 
                                dest_jpg
                            ]
                            subprocess.run(cmd_cover, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, creationflags=creation_flags)
                            
                            self.window.after(0, lambda p=dest_mp3: self.agregar_cancion_incremental(p))
                            self.subir_cancion_servidor(dest_mp4) # SUBIDA ORIGINAL
                        except Exception as e:
                            print(f"Error procesando MP4 {file}: {e}")

                    elif ext in ['.mp3', '.wav', '.ogg']:
                        # Copiar directo
                        dest_path = os.path.join(self.MUSIC_LIB_DIR, file)
                        try:
                            shutil.copy2(src_path, dest_path)
                            self.window.after(0, lambda p=dest_path: self.agregar_cancion_incremental(p))
                            self.subir_cancion_servidor(dest_path) # SUBIDA
                        except: pass
                    
                    # Actualizar barra
                    self.window.after(0, lambda v=i+1: self.dibujar_barra_import(v, total))
                
                # Finalizar
                self.window.after(0, lambda: self.lbl_cancion_actual.config(text="IMPORTACIÓN COMPLETADA"))
                self.window.after(3000, lambda: self.canvas_import.pack_forget()) # Ocultar barra
            
            threading.Thread(target=_proceso_importacion, daemon=True).start()

    def extraer_portada_archivo(self, audio_path, dest_base_path):
        """ Extrae la carátula del archivo de audio y la guarda como JPG """
        if not mutagen: return
        try:
            audio = mutagen.File(audio_path)
            img_data = None
            if audio:
                if 'APIC:' in audio: img_data = audio['APIC:'].data # MP3
                elif 'covr' in audio: img_data = audio['covr'][0] # M4A
                elif hasattr(audio, 'tags'): # ID3 genérico
                    for tag in audio.tags.values():
                        if hasattr(tag, 'FrameID') and tag.FrameID == 'APIC':
                            img_data = tag.data; break
            
            if img_data:
                with open(dest_base_path + ".jpg", "wb") as f:
                    f.write(img_data)
        except: pass

    def agregar_cancion_incremental(self, path):
        """ Añade una canción a la lista y UI sin recargar todo """
        if not os.path.exists(path): return
        song = self.obtener_metadatos_cancion(path)
        self.full_library_data.append(song)
        self.playlist_data.append(song)
        self.crear_tarjeta_cancion(song, len(self.playlist_data)-1)

    def obtener_metadatos_cancion(self, path):
        title = os.path.splitext(os.path.basename(path))[0]
        artist = "Desconocido"
        cover_tk = None
        duration = 0
        
        # 1. Buscar imagen externa (JPG/PNG) con el mismo nombre
        base_path = os.path.splitext(path)[0]
        img_data = None
        
        # Detectar si existe video asociado
        video_path = None
        if os.path.exists(base_path + ".mp4"):
            video_path = base_path + ".mp4"
        
        if os.path.exists(base_path + ".jpg"):
            try:
                with open(base_path + ".jpg", "rb") as f: img_data = f.read()
            except: pass
        elif os.path.exists(base_path + ".png"):
            try:
                with open(base_path + ".png", "rb") as f: img_data = f.read()
            except: pass

        if mutagen:
            try:
                audio = mutagen.File(path)
                if audio:
                    # Título
                    if 'TIT2' in audio: title = str(audio['TIT2'])
                    elif '\xa9nam' in audio: title = str(audio['\xa9nam'][0])
                    elif 'title' in audio: title = str(audio['title'][0])
                    
                    # Artista
                    if 'TPE1' in audio: artist = str(audio['TPE1'])
                    elif '\xa9ART' in audio: artist = str(audio['\xa9ART'][0])
                    elif 'artist' in audio: artist = str(audio['artist'][0])
                    
                    # Duración
                    if hasattr(audio.info, 'length'): duration = audio.info.length
                    
                    # Portada (Si no se encontró externa)
                    if not img_data:
                        if 'APIC:' in audio: img_data = audio['APIC:'].data # MP3
                        elif 'covr' in audio: img_data = audio['covr'][0] # M4A
                        elif hasattr(audio, 'tags'): # ID3 genérico
                            for tag in audio.tags.values():
                                if hasattr(tag, 'FrameID') and tag.FrameID == 'APIC':
                                    img_data = tag.data; break
                    
            except: pass
        
        if img_data:
            try:
                pil_img = Image.open(io.BytesIO(img_data))
                pil_img.thumbnail((50, 50))
                cover_tk = ImageTk.PhotoImage(pil_img)
            except: pass
        
        # Fallback de imagen
        if not cover_tk:
            try:
                # Usar logo.png que funciona correctamente
                pil_img = Image.open(resource_path("logo.png"))
                pil_img.thumbnail((50, 50))
                cover_tk = ImageTk.PhotoImage(pil_img)
            except: pass
            
        # Filtro final para asegurar que no queden extensiones en el título
        for ext in ['.mp3', '.wav', '.ogg', '.m4a', '.mp4']:
            if title.lower().endswith(ext):
                title = title[:-len(ext)]
                break

        return {'path': path, 'title': title, 'artist': artist, 'cover_img': cover_tk, 'duration': duration, 'video_path': video_path}

    def cargar_biblioteca_local(self):
        # Ejecutar la carga de biblioteca en un thread secundario para no bloquear la UI
        def cargar_en_thread():
            self.full_library_data = [] # Reiniciar maestra
            self.playlist_data = []
            folder = self.MUSIC_LIB_DIR

            if not os.path.exists(folder): return

            for file in os.listdir(folder):
                if file.lower().endswith(('.mp3', '.wav', '.ogg')):
                    path = os.path.join(folder, file)
                    song = self.obtener_metadatos_cancion(path)
                    self.playlist_data.append(song)
            
            # Guardar copia maestra para filtros
            self.full_library_data = list(self.playlist_data)
            self.library_view_data = list(self.full_library_data)

            # Actualizar UI en el thread principal
            if self.playlist_data:
                self.visor.root.after(0, self.actualizar_combo_artistas)
                self.visor.root.after(0, lambda: self.lbl_cancion_actual.config(text=f"{len(self.playlist_data)} PISTAS EN BIBLIOTECA"))
                self.visor.root.after(0, lambda: self.render_music_list())
            else:
                self.visor.root.after(0, lambda: self.lbl_cancion_actual.config(text="BIBLIOTECA VACÍA"))

        # Iniciar el thread
        thread = threading.Thread(target=cargar_en_thread, daemon=True)
        thread.start()

    def reproducir_seleccion(self, index):
        self.current_song_index = index
        self.iniciar_reproduccion()

    def iniciar_reproduccion(self):
        if not self.playlist_data: return
        try:
            # Cancelar timer de actualización anterior para evitar duplicados
            if self.update_timer:
                self.window.after_cancel(self.update_timer)
                self.update_timer = None
            
            song = self.playlist_data[self.current_song_index]
            path = os.path.abspath(song['path'])
            
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            self.is_playing = True
            set_keep_awake(True)
            self.seek_offset = 0
            self.user_dragging = False
            self.last_sent_servo_angle = 180

            # --- ACTUALIZAR WINDOWS SMTC ---
            cover_path = None
            base_path = os.path.splitext(path)[0]
            if os.path.exists(base_path + ".jpg"): cover_path = base_path + ".jpg"
            elif os.path.exists(base_path + ".png"): cover_path = base_path + ".png"
            self.smtc_handler.update(title=song['title'], 
                                   artist=song['artist'], 
                                   cover_path=cover_path, 
                                   status="playing")

            # Enviar título de la canción al Arduino para el LCD
            display_title = (song['title'][:31]) if len(song['title']) > 32 else song['title']
            self._send_to_arduino(f"S:{display_title}\n")

            # Actualizar la UI (carátula, títulos, etc.)
            self._update_player_ui_on_song_change()

            # Configurar barra de progreso
            self.dibujar_barra_progreso(0)
            self.song_duration = song.get('duration', 0)
            if self.song_duration <= 0: self.song_duration = 100 # Fallback
            self.actualizar_barra_progreso()
            
            # Actualizar Overlay
            self.visor.actualizar_musica_overlay(song)
            
            self.check_music_end()
        except Exception as e:
            print(f"Error reproduciendo: {e}")
            self.next_song()

    def get_current_audio_time(self):
        """ Retorna el tiempo maestro del audio para sincronizar el video """
        if self.is_playing and pygame.mixer.music.get_busy():
            return self.seek_offset + (pygame.mixer.music.get_pos() / 1000.0)
        return self.seek_offset

    def detener_video_interno(self):
        if self.playing_video and hasattr(self, 'videoplayer') and self.videoplayer:
            self.videoplayer.stop()
            self.videoplayer.destroy()
            self.videoplayer = None
        self.playing_video = False

    def actualizar_barra_progreso(self):
        if self.is_playing and not self.user_dragging and self.song_duration > 0:
            # SIEMPRE usar el tiempo de audio como maestro (evita saltos visuales)
            current_pos = self.seek_offset + (pygame.mixer.music.get_pos() / 1000.0)
            duration = self.song_duration
            
            if duration > 0:
                pct = min(1.0, current_pos / duration)
                self.dibujar_barra_progreso(pct)
                
                # --- LÓGICA DE SERVO ANTI-JITTER ---
                target_angle = 180 - int(pct * 180)
                # Durante la reproducción normal, solo permitir que el ángulo disminuya.
                # Esto filtra el "ruido" de get_pos() que puede hacer que el ángulo
                # salte entre dos valores enteros (ej. 162 -> 161 -> 162), causando el "dudar".
                if target_angle < self.last_sent_servo_angle:
                    self._send_to_arduino(f"V:{target_angle}\n")
                    self.last_sent_servo_angle = target_angle
            
            # Actualizar etiqueta de tiempo
            cur_m, cur_s = divmod(int(current_pos), 60)
            dur_m, dur_s = divmod(int(duration), 60)
            try:
                self.lbl_player_time.config(text=f"{cur_m:02}:{cur_s:02} / {dur_m:02}:{dur_s:02}")
            except: pass
        
        if self.is_playing:
            # Reducir el tiempo para un movimiento más suave del servo
            self.update_timer = self.window.after(100, self.actualizar_barra_progreso)

    def dibujar_barra_progreso(self, pct):
        """ Dibuja el rectángulo de progreso en el Canvas """
        try:
            w = self.canvas_progreso.winfo_width()
            h = self.canvas_progreso.winfo_height()
            self.canvas_progreso.delete("all")
            
            # Fondo (ya es #111 por bg del canvas)
            # Relleno
            fill_w = int(w * pct)
            self.canvas_progreso.create_rectangle(0, 0, fill_w, h, fill=self.color_tema, width=0)
        except: pass

    def on_seek_click(self, event):
        self.user_dragging = True
        self.calcular_seek_desde_evento(event)

    def on_seek_drag(self, event):
        self.calcular_seek_desde_evento(event)

    def on_seek_release(self, event):
        try:
            self.calcular_seek_desde_evento(event, aplicar=True)
        except: pass
        finally:
            self.user_dragging = False

    def calcular_seek_desde_evento(self, event, aplicar=False):
        w = self.canvas_progreso.winfo_width()
        if w == 0: return
        
        x = max(0, min(event.x, w))
        pct = x / w
        
        # Visual inmediato
        self.dibujar_barra_progreso(pct)
        
        if aplicar:
            if self.song_duration > 0:
                nuevo_tiempo = pct * self.song_duration
                try:
                    # --- NUEVO: Actualizar la posición del servo después de un seek ---
                    # Esto permite que el servo salte a la nueva posición (hacia adelante o atrás)
                    # y establece un nuevo punto de partida para el movimiento suave.
                    new_angle = 180 - int(pct * 180)
                    if abs(new_angle - self.last_sent_servo_angle) > 0:
                        self.last_sent_servo_angle = new_angle
                        self._send_to_arduino(f"V:{new_angle}\n")

                    pygame.mixer.music.play(start=float(nuevo_tiempo))
                    self.seek_offset = float(nuevo_tiempo)
                except: pass

    def volume_up_internal(self):
        try:
            current = pygame.mixer.music.get_volume()
            new_vol = min(1.0, current + 0.05)
            pygame.mixer.music.set_volume(new_vol)
            if hasattr(self, 'vol_slider'):
                self.vol_slider.set(new_vol * 100)
        except: pass

    def volume_down_internal(self):
        try:
            current = pygame.mixer.music.get_volume()
            new_vol = max(0.0, current - 0.05)
            pygame.mixer.music.set_volume(new_vol)
            if hasattr(self, 'vol_slider'):
                self.vol_slider.set(new_vol * 100)
        except: pass

    def stop_music_internal(self):
        try:
            if self.update_timer:
                self.window.after_cancel(self.update_timer)
                self.update_timer = None
            
            pygame.mixer.music.stop()
            self.detener_video_interno()
            self.is_playing = False
            set_keep_awake(False) # Windows puede dormir
            try:
                self.btn_play.config(text=" ▶ ")
                self.lbl_cancion_actual.config(text="REPRODUCCIÓN DETENIDA")
            except: pass
            if self.smtc_handler.smtc: self.smtc_handler.smtc.playback_status = media.MediaPlaybackStatus.STOPPED
            self.visor.actualizar_musica_overlay(None)
            self._send_to_arduino("S: \n") # Limpiar canción en el LCD
            self.dibujar_barra_progreso(0)
        except: pass

    def check_music_end(self):
        """ Verifica si la música terminó para pasar a la siguiente """
        if self.is_playing:
            # Si la música no está sonando pero el flag dice que sí, es que terminó
            if not pygame.mixer.music.get_busy():
                if self.loop_mode:
                    self.iniciar_reproduccion() # Repetir misma
                else:
                    self.next_song() # Siguiente
            else:
                self.window.after(1000, self.check_music_end)

    def play_pause_music(self):
        if not self.playlist_data: return
        if self.is_playing:
            pygame.mixer.music.pause()
            self.is_playing = False
            set_keep_awake(False)
            if self.playing_video and hasattr(self, 'videoplayer') and self.videoplayer:
                self.videoplayer.pause()
            try:
                self.btn_play.config(text=" ▶ ")
            except:
                pass
            if self.smtc_handler.smtc: self.smtc_handler.smtc.playback_status = media.MediaPlaybackStatus.PAUSED
            # Opcional: self.visor.actualizar_musica_overlay(None) si quieres ocultarlo al pausar
        else:
            # Si estaba pausada, despausar. Si no había nada, iniciar.
            if pygame.mixer.music.get_pos() > 0:
                pygame.mixer.music.unpause()
                if self.playing_video and hasattr(self, 'videoplayer') and self.videoplayer:
                    self.videoplayer.play()
                self.actualizar_barra_progreso() # Reiniciar loop de barra
            else:
                self.iniciar_reproduccion()
            self.is_playing = True
            set_keep_awake(True)
            if self.smtc_handler.smtc: self.smtc_handler.smtc.playback_status = media.MediaPlaybackStatus.PLAYING
            try:
                self.btn_play.config(text=" ⏸ ")
            except:
                pass
            self.check_music_end()

    def next_song(self):
        if not self.playlist_data: return
        self.current_song_index = (self.current_song_index + 1) % len(self.playlist_data)
        self.iniciar_reproduccion()

    def prev_song(self):
        if not self.playlist_data: return
        self.current_song_index = (self.current_song_index - 1) % len(self.playlist_data)
        self.iniciar_reproduccion()

    def mezclar_lista(self):
        """ Reordena físicamente la lista para el modo aleatorio """
        if not self.playlist_data: return
        
        random.shuffle(self.playlist_data)
        self.render_music_list()
        
        # Reiniciar índice
        self.current_song_index = 0
        self.lbl_cancion_actual.config(text="LISTA MEZCLADA (ALEATORIO)")

    def toggle_loop(self):
        self.loop_mode = not self.loop_mode
        color = self.color_tema if self.loop_mode else "white"
        self.btn_loop.config(fg=color)

    def hablar_alerta(self, mision):
        """ Voz directa de Blitzo para alertas de misión """
        texto = f"Comandante, ha llegado la hora de la misión: {mision}"
        
        # Reproducir audio
        threading.Thread(target=lambda: self.visor.reproducir_respuesta(texto), daemon=True).start()
        
        # Mensaje visual tipo alarma
        self.window.after(0, lambda: messagebox.showinfo("ALERTA DE MISIÓN", f"¡ATENCIÓN COMANDANTE!\n\nEs hora de: {mision}"))

    def seleccionar_dia_tactico(self, dia):
        """ Marca el día y refresca la lista de objetivos de forma blindada """
        self.dia_seleccionado = dia
        self.lbl_info_dia.config(text=f" OBJETIVOS: DÍA {dia} ")
        
        # 1. Resaltado visual de los botones del calendario
        for d, btn in self.botones_dias.items():
            btn.config(bg="#111", fg="white")
        if dia in self.botones_dias:
            self.botones_dias[dia].config(bg=self.color_tema, fg="black")

        # 2. Preparar el panel de misiones
        self.lista_tareas.config(state='normal')
        self.lista_tareas.delete("1.0", "end")
        
        # Limpiar botones de borrado previos para no saturar la memoria
        if hasattr(self, 'botones_borrar'):
            for b in self.botones_borrar:
                try: b.destroy()
                except: pass
        self.botones_borrar = []

        def consultar():
            try:
                # Petición al Core
                res = requests.get(f"{SERVER_URL}/blitzo_calendar", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    eventos = res.json()
                    encontrados = 0
                    
                    for e in eventos:
                        try:
                            # 🔥 COMPARACIÓN BLINDADA: Convertimos a INT para coincidir con el JSON
                            dia_ev = int(e.get('dia'))
                            mes_ev = int(e.get('mes'))
                            
                            if dia_ev == int(dia) and mes_ev == int(self.mes_visual):
                                encontrados += 1
                                hora = e.get('hora', '00:00')
                                mision = e.get('mision', 'Misión sin nombre')
                                
                                # Insertar el texto de la misión en el panel
                                self.window.after(0, lambda h=hora, m=mision: self.lista_tareas.insert("end", f"[{h}] {m}  "))
                                
                                # Crear el botón de borrado táctico
                                btn_del = tk.Button(
                                    self.lista_tareas, 
                                    text=" X ", 
                                    bg="#440000", 
                                    fg="white",
                                    font=("Consolas", 7, "bold"), 
                                    bd=0, 
                                    padx=5,
                                    activebackground="red",
                                    command=lambda ev=e: self.borrar_mision(ev)
                                )
                                
                                # Insertar el botón en la misma línea
                                self.window.after(0, lambda b=btn_del: self.lista_tareas.window_create("end", window=b))
                                self.window.after(0, lambda: self.lista_tareas.insert("end", "\n\n"))
                                self.botones_borrar.append(btn_del)
                        
                        except (ValueError, TypeError):
                            continue # Si un dato está corrupto, pasamos al siguiente
                    
                    if encontrados == 0:
                        self.window.after(0, lambda: self.lista_tareas.insert("end", "Sector despejado. No hay misiones asignadas."))
                
                # Bloqueamos el widget para que el usuario no escriba dentro de la lista
                self.window.after(0, lambda: self.lista_tareas.config(state='disabled'))
                
            except Exception as ex:
                print(f"[ERROR CRÍTICO]: Fallo en reconocimiento de área: {ex}")
                self.window.after(0, lambda: self.lista_tareas.insert("end", "Error de enlace con el servidor central."))

        # Ejecutamos en un hilo para no congelar la interfaz del Comandante
        threading.Thread(target=consultar, daemon=True).start()

    def borrar_mision(self, evento):
        """ Elimina el objetivo del mapa táctico """
        try:
            # Añadimos el perfil al evento para que el server sepa de dónde borrar
            evento["perfil"] = self.usuario_activo
            res = requests.post(f"{SERVER_URL}/delete_calendar_event", json=evento, timeout=5)
            if res.status_code == 200:
                self.seleccionar_dia_tactico(self.dia_seleccionado)
                self.marcar_dias_con_misiones()
        except Exception as e: print(f"Error al borrar: {e}")

    def marcar_dias_con_misiones(self):
        """ Consulta eventos y pone un punto en los días ocupados """
        def _bg_task():
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_calendar", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    eventos = res.json()
                    dias_ocupados = set()
                    for e in eventos:
                        try:
                            if int(e.get('mes')) == self.mes_visual:
                                dias_ocupados.add(int(e.get('dia')))
                        except: pass
                    
                    self.window.after(0, lambda: self._actualizar_dots_ui(dias_ocupados))
            except: pass
        threading.Thread(target=_bg_task, daemon=True).start()

    def _actualizar_dots_ui(self, dias_ocupados):
        for d, lbl in self.dots_dias.items():
            lbl.config(text="•" if d in dias_ocupados else "")

    def consultar_dia(self, dia):
        """ Muestra las misiones del día en el panel derecho """
        self.lista_tareas.delete("1.0", "end")
        self.lista_tareas.insert("1.0", f"--- OBJETIVOS PARA EL DÍA {dia} ---\n\n")
        
        def hilo_consulta():
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_calendar", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    eventos = res.json()
                    # Filtrar misiones de ese día (asumiendo mes actual)
                    mes_actual = datetime.now().month
                    misiones_dia = [e for e in eventos if e['dia'] == dia and e['mes'] == mes_actual]
                    
                    if not misiones_dia:
                        self.window.after(0, lambda: self.lista_tareas.insert("end", "No hay misiones asignadas. Sector despejado."))
                    else:
                        for e in misiones_dia:
                            self.window.after(0, lambda m=e: self.lista_tareas.insert("end", f"[-] {m['mision']}\n", "nota_estilo"))
                
                # También le preguntamos a Blitzo su opinión táctica
                self.comunicacion_nucleo(f"¿Qué tengo pendiente para el día {dia} de este mes?")
            except:
                self.window.after(0, lambda: self.lista_tareas.insert("end", "Error al conectar con la base de datos."))

        threading.Thread(target=hilo_consulta, daemon=True).start()

    def gestionar_cambio_pestaña(self, event):
        # Limpiar estados y teclas de juegos al cambiar de pestaña
        self.snake_running = False
        self.tetris_running = False
        self.si_running = False
        for k in ["<Left>", "<Right>", "<Up>", "<Down>", "a", "A", "s", "S", "d", "D", "w", "W", "<space>"]:
            self.window.unbind(k)
            
        pestaña = self.notebook.tab(self.notebook.select(), "text")
        if "CALENDARIO" in pestaña:
            self.setup_calendario_visual()

    def abrir_en_navegador_real(self, url):
        """ Abre la URL en el navegador del PC, donde ya tiene sus sesiones """
        webbrowser.open(url)
        self.insertar_mensaje(f"Abriendo enlace externo en el navegador del Comandante.", "blitzo")

    def setup_chat(self):
        self.archivo_adjunto = None
        self.chat_view_mode = "text"

        # --- BARRA SUPERIOR DE MODO ---
        self.chat_mode_bar = tk.Frame(self.tab_chat, bg="black", pady=5)
        self.chat_mode_bar.pack(side='top', fill='x')
        
        self.btn_toggle_mode = tk.Button(self.chat_mode_bar, text=" 🎙️ MODO VOZ (ORBE) ", 
                                         bg="#111", fg="#444", font=("Consolas", 9, "bold"),
                                         bd=1, relief="flat", cursor="hand2", command=self.toggle_chat_mode,
                                         state='disabled')
        self.btn_toggle_mode.pack(side='right', padx=20)

        # Contenedor principal para las vistas
        self.chat_views_container = tk.Frame(self.tab_chat, bg="black")
        self.chat_views_container.pack(fill='both', expand=True)

        # --- VISTA 1: CHAT DE TEXTO ---
        self.frame_text_chat = tk.Frame(self.chat_views_container, bg="black")
        self.frame_text_chat.pack(fill='both', expand=True)

        # 1. Barra de comandos
        self.entry_frame = tk.Frame(self.frame_text_chat, bg="#1a1a1a")
        self.entry_frame.pack(side='bottom', fill='x', padx=5, pady=5)

        self.entry_msg = tk.Entry(self.entry_frame, bg="#222", fg="white", 
                                  insertbackground=self.color_tema, bd=0, font=("Arial", 11))
        self.entry_msg.pack(side='left', fill='x', expand=True, padx=5, pady=10)
        self.entry_msg.bind("<Return>", lambda e: self.procesar_envio())
        self.entry_msg.bind("<Control-v>", lambda e: self.pegar_desde_portapapeles())

        self.btn_send = tk.Button(self.entry_frame, text=" ENVIAR ", bg=self.color_secundario, 
                                  fg="black", font=("Arial", 9, "bold"), bd=0, 
                                  padx=15, command=self.procesar_envio)
        self.btn_send.pack(side='right', padx=5)

        # 2. Barra de Inteligencia
        self.file_bar = tk.Frame(self.frame_text_chat, bg="#1a1a1a")
        self.file_bar.pack(side='bottom', fill='x', padx=5, pady=2)

        self.lbl_archivo = tk.Label(self.file_bar, text="Sin archivos cargados", 
                                     bg="#1a1a1a", fg="#555", font=("Arial", 8, "italic"))
        self.lbl_archivo.pack(side='left', padx=10)

        self.btn_adjuntar = tk.Button(self.file_bar, text=" 📎 ADJUNTAR ", 
                                       command=self.adjuntar_archivo, 
                                       bg="#333", fg=self.color_tema, font=("Arial", 8, "bold"),
                                       bd=1, relief="flat", padx=10)
        self.btn_adjuntar.pack(side='right', padx=5)

        # 3. Pantalla de comunicaciones
        self.chat_display = tk.Text(self.frame_text_chat, bg="black", fg="white", 
                                    font=("Consolas", 10), bd=0, padx=10, pady=10, 
                                    state='disabled', wrap='word')
        self.chat_display.pack(side='top', fill='both', expand=True)
        self.chat_display.tag_configure("usuario", justify='right', foreground=self.color_secundario)
        self.chat_display.tag_configure("blitzo", justify='left', foreground=self.color_tema)

        # --- VISTA 2: ASISTENTE DE VOZ (ORBE) ---
        self.frame_voice_chat = tk.Frame(self.chat_views_container, bg="black")
        self.setup_voice_interface()

    def toggle_chat_mode(self):
        """ Intercambia entre vista de chat clásico y orbe de voz """
        if self.chat_view_mode == "text":
            self.chat_view_mode = "voice"
            self.btn_toggle_mode.config(text=" ⌨️ MODO CHAT (TEXTO) ")
            self.frame_text_chat.pack_forget()
            self.frame_voice_chat.pack(fill='both', expand=True)
            self.animate_orb()
        else:
            self.chat_view_mode = "text"
            self.btn_toggle_mode.config(text=" 🎙️ MODO VOZ (ORBE) ")
            self.frame_voice_chat.pack_forget()
            self.frame_text_chat.pack(fill='both', expand=True)

    def setup_voice_interface(self):
        self.orb_canvas = tk.Canvas(self.frame_voice_chat, bg="black", highlightthickness=0)
        self.orb_canvas.pack(fill='both', expand=True)

        self.btn_orb_mic = tk.Button(self.frame_voice_chat, text=" [ CLIC O DI 'HEY BLITZ' ] ", 
                                     bg="#111", fg="white", font=("Consolas", 10, "bold"),
                                     bd=1, relief="solid", highlightbackground=self.color_tema,
                                     command=self.visor.escuchar_orden)
        self.btn_orb_mic.place(relx=0.5, rely=0.80, anchor='center')

        # --- BOTONES DE ENTRENAMIENTO (DENTRO DEL MODO VOZ) ---
        self.train_frame = tk.Frame(self.frame_voice_chat, bg="black")
        self.train_frame.place(relx=0.5, rely=0.92, anchor='center')

        tk.Label(self.train_frame, text="MEJORAR RECONOCIMIENTO:", bg="black", fg="#555", font=("Arial", 7, "bold")).pack()
        
        btns_row = tk.Frame(self.train_frame, bg="black")
        btns_row.pack()

        self.btn_train_pos = tk.Button(btns_row, text=" ⏺ GRABAR 'HEY BLITZ' ", bg="#001100", fg="#00ff00", 
                                       font=("Consolas", 8), bd=1, relief="flat", command=lambda: self.grabar_muestra_ww("pos"))
        self.btn_train_pos.pack(side='left', padx=5)

        self.btn_train_neg = tk.Button(btns_row, text=" ⏺ GRABAR RUIDO/OTROS ", bg="#110000", fg="#ff4444", 
                                       font=("Consolas", 8), bd=1, relief="flat", command=lambda: self.grabar_muestra_ww("neg"))
        self.btn_train_neg.pack(side='left', padx=5)

        # Etiqueta de estatus específica para la vista del orbe
        self.lbl_ww_status_orb = tk.Label(self.frame_voice_chat, text=self.visor.current_engine_status_text, 
                                          bg="black", fg=self.visor.current_engine_status_color, font=("Consolas", 7))
        self.lbl_ww_status_orb.place(relx=0.02, rely=0.98, anchor='sw')
        self.orb_pulse_val = 0.0

    def update_ww_engine_status_label(self):
        """ Actualiza la etiqueta del motor de wake word en la ventana de settings. """
        # Buscamos todas las etiquetas de estado posibles (en Chat y en Sistema)
        for attr in ['lbl_ww_engine_status', 'lbl_ww_status_orb']:
            if hasattr(self, attr):
                lbl = getattr(self, attr)
                if lbl.winfo_exists():
                    lbl.config(text=self.visor.current_engine_status_text, fg=self.visor.current_engine_status_color)

    def animate_orb(self):
        if self.chat_view_mode != "voice" or not self.window.winfo_exists():
            return

        self.orb_canvas.delete("orb")
        
        w = self.orb_canvas.winfo_width()
        h = self.orb_canvas.winfo_height()
        if w <= 1: w = 950; h = 550 # Fallback inicial
        
        cx, cy = w // 2, h // 2
        
        # Detección de estados desde el visor
        is_listening = getattr(self.visor, 'gemini_mic_active', False)
        is_speaking = getattr(self.visor, 'hablando', False)
        
        if is_speaking:
            color = self.color_tema
            base_radius = 130
            self.orb_pulse_val += 0.25 # Más rápido al hablar
            self.btn_orb_mic.config(text=" BLITZO ESTÁ HABLANDO... ", fg=self.color_tema)
        elif is_listening:
            color = self.color_secundario
            base_radius = 100
            self.orb_pulse_val += 0.15
            self.btn_orb_mic.config(text=" ESCUCHANDO COMANDANTE... ", fg=self.color_secundario)
        else:
            color = "#222" # Apagado
            base_radius = 70
            self.orb_pulse_val += 0.05
            self.btn_orb_mic.config(text=" [ CLIC O DI 'HEY BLITZ' ] ", fg="white")

        oscillation = math.sin(self.orb_pulse_val) * (25 if is_speaking else 15 if is_listening else 5)
        r = base_radius + oscillation
        
        # Capas de resplandor (Más capas para menos pixelación)
        for i in range(6, 0, -1):
            alpha_r = r + (i * 12)
            self.orb_canvas.create_oval(cx-alpha_r, cy-alpha_r, cx+alpha_r, cy+alpha_r, 
                                        outline=color, width=2, tags="orb")

        # Núcleo del orbe
        self.orb_canvas.create_oval(cx-r, cy-r, cx+r, cy+r, fill=color, outline="white", width=2, tags="orb")
        
        # Reflejo de brillo (CENTRADO)
        br_size = r * 0.25
        # Centramos el brillo completamente en el núcleo
        bx, by = cx, cy
        self.orb_canvas.create_oval(bx-br_size, by-br_size, bx+br_size, by+br_size, fill="white", outline="", tags="orb")

        self.window.after(16, self.animate_orb) # ~60 FPS para suavidad total

    def grabar_muestra_ww(self, tipo):
        """ Graba una muestra de 2 segundos para entrenar el Wake Word """
        folder = self.visor.WW_POS_DIR if tipo == "pos" else self.visor.WW_NEG_DIR
        if not os.path.exists(folder): os.makedirs(folder)
        
        self.insertar_mensaje(f"🎤 GRABANDO MUESTRA ({tipo.upper()})... ¡HABLA YA!", "blitzo")
        
        def _thread():
            try:
                p = pyaudio.PyAudio()
                stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=1024)
                frames = [stream.read(1024) for _ in range(0, int(16000 / 1024 * 2))]
                stream.stop_stream(); stream.close(); p.terminate()
                
                path = os.path.join(folder, f"sample_{int(time.time())}.wav")
                with wave.open(path, 'wb') as wf:
                    wf.setnchannels(1); wf.setsampwidth(p.get_sample_size(pyaudio.paInt16)); wf.setframerate(16000); wf.writeframes(b''.join(frames))
                
                self.window.after(0, lambda: self.insertar_mensaje(f"✅ Muestra guardada en {tipo.upper()}.", "blitzo"))
            except Exception as e:
                self.window.after(0, lambda: self.insertar_mensaje(f"❌ Error grabando: {e}", "blitzo"))

        threading.Thread(target=_thread, daemon=True).start()

    def pegar_desde_portapapeles(self, event=None):
        """ Captura táctica de imágenes directamente de la memoria """
        try:
            # Aquí usamos PIL (Pillow)
            img = ImageGrab.grabclipboard()
            if isinstance(img, Image.Image):
                temp_dir = os.path.join(get_user_data_dir(), "temp_clipboard")
                if not os.path.exists(temp_dir):
                    os.makedirs(temp_dir)

                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                ruta_temp = os.path.join(temp_dir, f"clip_{timestamp}.png")
                img.save(ruta_temp, "PNG")

                self.archivo_adjunto = ruta_temp
                self.lbl_archivo.config(text=f"📋 Imagen detectada: clip_{timestamp}.png", fg=self.color_secundario)
                self.btn_adjuntar.config(bg=self.color_tema, fg="black")
                return "break" # Evita que se pegue texto si también había texto
        except Exception as e:
            print(f"[ERROR PORTAPAPELES]: {e}")
        return None

    def setup_sistema(self):
        self.sys_container = tk.Frame(self.tab_settings, bg='black', padx=30, pady=20)
        self.sys_container.pack(fill='both', expand=True)
        
        # --- AUDIO ---
        self.audio_frame = tk.LabelFrame(self.sys_container, text="", bg="black", fg=self.color_tema, font=("Consolas", 10, "bold"), bd=1, relief="flat", padx=20, pady=15)
        self.audio_frame.pack(fill='x', pady=10)
        tk.Label(self.audio_frame, text="VOLUMEN DE RESPUESTA NÚCLEO", bg="black", fg="white", font=("Arial", 9)).pack(anchor='w')
        self.vol_slider = tk.Scale(self.audio_frame, from_=0, to=100, orient='horizontal', bg="black", fg=self.color_tema, highlightthickness=0, length=400, command=self.ajustar_volumen)
        self.vol_slider.set(80)
        self.vol_slider.pack(fill='x', pady=(5, 15))
        
        # Botón Wake Word
        ww_text = " WAKE WORD: ON " if self.visor.wake_word_active else " WAKE WORD: OFF "
        ww_bg = self.color_tema if self.visor.wake_word_active else "#222"
        ww_fg = "black" if self.visor.wake_word_active else "white"
        
        self.btn_wake_word = tk.Button(self.audio_frame, text=ww_text, bg=ww_bg, fg=ww_fg, 
                                       font=("Arial", 9, "bold"), bd=1, height=2, 
                                       command=self.toggle_wake_word)
        self.btn_wake_word.pack(fill='x', pady=5)

        self.btn_save_pos = tk.Button(self.audio_frame, text=" GUARDAR CONFIGURACIÓN ACTUAL ", bg="#222", fg=self.color_tema, font=("Arial", 9, "bold"), bd=1, relief="groove", height=2, command=self.guardar_configuracion)
        self.btn_save_pos.pack(fill='x', pady=5)
        
        self.ui_frame = tk.LabelFrame(self.sys_container, text="", bg="black", fg=self.color_tema, font=("Consolas", 10, "bold"), bd=1, relief="flat", padx=20, pady=15)
        self.ui_frame.pack(fill='x', pady=10)
        
        # Texto dinámico según estado actual
        txt_avatar = " MOSTRAR AVATAR " if not self.visor.root.winfo_viewable() else " OCULTAR AVATAR "
        
        self.btn_avatar = tk.Button(self.ui_frame, text=txt_avatar, bg="#222", fg="white", font=("Arial", 9), bd=1, height=2, command=self.alternar_avatar_completo)
        self.btn_avatar.pack(fill='x')

        # Botón para actualizar cliente (datos)
        self.btn_update_client = tk.Button(self.ui_frame, text=" 🔄 ACTUALIZAR DATOS DEL CLIENTE ", bg="#004444", fg=self.color_secundario, font=("Arial", 9, "bold"), bd=1, height=2, command=self.actualizar_cliente_completo)
        self.btn_update_client.pack(fill='x', pady=(5, 0))

        self.btn_startup = tk.Button(self.ui_frame, text=" INICIAR CON WINDOWS: ... ", bg="#222", fg="white", font=("Arial", 9), bd=1, height=2, command=self.toggle_startup)
        self.btn_startup.pack(fill='x', pady=(5, 0))
        
        # Botón para mover el indicador
        self.btn_move = tk.Button(self.ui_frame, text=" MOVER INDICADOR: BLOQUEADO ", bg="#222", fg="white", font=("Arial", 9), bd=1, height=2, command=self.toggle_move_overlay)
        self.btn_move.pack(fill='x', pady=(5, 0))
        
        self.check_startup_status()
        self.btn_shutdown = tk.Button(self.sys_container, text=" ⚠ APAGADO TOTAL DEL SISTEMA (PURGA) ", bg="#300000", fg="#ff4444", font=("Arial", 10, "bold"), bd=1, relief="ridge", height=2, command=self.shutdown_completo)
        self.btn_shutdown.pack(side='bottom', fill='x', pady=20)
        
        self.btn_logout = tk.Button(self.sys_container, text=" CERRAR SESIÓN (CAMBIAR PERFIL) ", bg="#442200", fg="#ffaa00", font=("Arial", 9, "bold"), bd=1, relief="ridge", height=2, command=self.cerrar_sesion)
        self.btn_logout.pack(side='bottom', fill='x', pady=5)

    def toggle_wake_word(self):
        self.visor.wake_word_active = not self.visor.wake_word_active
        ww_text = " WAKE WORD: ON " if self.visor.wake_word_active else " WAKE WORD: OFF "
        ww_bg = self.color_tema if self.visor.wake_word_active else "#222"
        ww_fg = "black" if self.visor.wake_word_active else "white"
        self.btn_wake_word.config(text=ww_text, bg=ww_bg, fg=ww_fg)
        self.guardar_configuracion()

    def actualizar_cliente_completo(self):
        """ Refresca toda la información del cliente desde el servidor """
        self.insertar_mensaje("🔄 Sincronizando datos con el núcleo...", "blitzo")
        
        # 1. Chat
        self.cargar_historial_inicial()
        
        # 2. Notas
        self.refrescar_notas()
        
        # 3. Calendario
        self.marcar_dias_con_misiones()
        if hasattr(self, 'dia_seleccionado'):
            self.seleccionar_dia_tactico(self.dia_seleccionado)
            
        # 4. Música
        threading.Thread(target=self.sincronizar_musica_servidor, daemon=True).start()
        self.cargar_biblioteca_local()
        
        # 5. Historias
        if self.current_stories_view == 'chars':
            self.vista_home_historias()
        elif self.current_stories_view == 'stories' and hasattr(self, 'current_char_view'):
             self.ver_historias_personaje(self.current_char_view)

    def setup_appdata_folder(self):
        """Configura la carpeta de Blitzo en AppData y copia los archivos necesarios"""
        try:
            import winreg
        except ImportError:
            return None

        # Obtener la ruta de AppData
        appdata_path = os.path.join(os.environ.get('APPDATA', ''), 'Blitzo')
        os.makedirs(appdata_path, exist_ok=True)

        # Archivos que necesitamos copiar
        files_to_copy = [
            'blitzo_cliente.py',
            'logo.png',
            'blitzo3.png',
            'blitzo_config.json',
            'blitzo_profile.json'
        ]

        # Copiar archivos necesarios
        copied_files = 0
        for file_name in files_to_copy:
            source_path = os.path.join(os.getcwd(), file_name)
            dest_path = os.path.join(appdata_path, file_name)

            if os.path.exists(source_path):
                try:
                    # Verificar si el archivo está bloqueado (caso especial para el script principal)
                    if file_name == 'blitzo_cliente.py':
                        try:
                            # Intentar abrir el archivo para escritura para verificar si está bloqueado
                            with open(source_path, 'r+', encoding='utf-8'):
                                pass
                        except (IOError, OSError):
                            # El archivo está bloqueado (probablemente porque se está ejecutando)
                            print(f"[INFO]: {file_name} está en uso, omitiendo copia (se usará desde AppData)")
                            continue

                    shutil.copy2(source_path, dest_path)
                    copied_files += 1
                    print(f"[SISTEMA]: Copiado {file_name} a AppData")
                except Exception as e:
                    # Manejar específicamente el error de archivo bloqueado
                    if "[WinError 32]" in str(e):
                        print(f"[INFO]: {file_name} está bloqueado por otro proceso, omitiendo")
                    else:
                        print(f"[ERROR]: No se pudo copiar {file_name}: {e}")

        # Crear carpetas de datos si existen
        data_dirs = ['datos_usuarios', 'biblioteca_musical']
        for dir_name in data_dirs:
            source_dir = os.path.join(os.getcwd(), dir_name)
            dest_dir = os.path.join(appdata_path, dir_name)

            if os.path.exists(source_dir):
                try:
                    shutil.copytree(source_dir, dest_dir, dirs_exist_ok=True)
                    print(f"[SISTEMA]: Copiada carpeta {dir_name} a AppData")
                except Exception as e:
                    print(f"[ERROR]: No se pudo copiar carpeta {dir_name}: {e}")

        print(f"[SISTEMA]: Carpeta AppData configurada en {appdata_path}")
        return appdata_path

    def toggle_startup(self):
        try:
            import winreg
        except ImportError:
            return

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        app_name = "BlitzoCentinela"

        # Definir ruta de instalación correcta según el instalador
        user_profile = os.environ.get('USERPROFILE')
        install_dir = os.path.join(user_profile, 'Blitzo')
        script_path = os.path.join(install_dir, 'blitzo_cliente.py')
        
        # Usar pythonw para ocultar consola si existe
        python_exe = sys.executable.replace("python.exe", "pythonw.exe")
        if not os.path.exists(python_exe):
            python_exe = sys.executable

        if getattr(sys, 'frozen', False):
            exe_path = f'"{sys.executable}"'
        else:
            # Forzar la ruta de instalación estándar
            exe_path = f'"{python_exe}" "{script_path}"'

        try:
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
            try:
                winreg.QueryValueEx(key, app_name)
                winreg.DeleteValue(key, app_name)
                self.btn_startup.config(text=" INICIAR CON WINDOWS: OFF ", bg="#222")
                self.insertar_mensaje("Eliminado del inicio de sistema.", "blitzo")
            except FileNotFoundError:
                winreg.SetValueEx(key, app_name, 0, winreg.REG_SZ, exe_path)
                self.btn_startup.config(text=" INICIAR CON WINDOWS: ON ", bg=self.color_tema)
                self.insertar_mensaje(f"Configurado para iniciar con el sistema.", "blitzo")
            winreg.CloseKey(key)
        except Exception as e:
            print(f"Error registry: {e}")
            self.insertar_mensaje(f"Error al configurar inicio: {e}", "blitzo")

    def check_startup_status(self):
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            app_name = "BlitzoCentinela"
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ)
            try:
                winreg.QueryValueEx(key, app_name)
                self.btn_startup.config(text=" INICIAR CON WINDOWS: ON ", bg=self.color_tema)
            except FileNotFoundError:
                self.btn_startup.config(text=" INICIAR CON WINDOWS: OFF ", bg="#222")
            winreg.CloseKey(key)
        except:
            pass

    def guardar_configuracion(self):
        try:
            x = self.visor.root.winfo_x()
            y = self.visor.root.winfo_y()
            hide_avatar = not self.visor.root.winfo_viewable()
            
            config_path = os.path.join(get_user_data_dir(), "blitzo_config.json")
            
            # Cargar configuración existente para no sobreescribir otros valores
            config_data = {}
            if os.path.exists(config_path):
                try:
                    with open(config_path, "r") as f:
                        config_data = json.load(f)
                except (json.JSONDecodeError, IOError):
                    pass # Si está corrupto o vacío, empezamos de cero

            # Actualizar los valores que gestionamos aquí
            config_data.update({
                'x': x, 'y': y,
                'wake_word': self.visor.wake_word_active,
                'hide_avatar': hide_avatar,
                'theme': self.current_theme_name
            })
            
            with open(config_path, "w") as f:
                json.dump(config_data, f, indent=2) # Usar indent para legibilidad
            self.insertar_mensaje(f"Configuración guardada.", "blitzo")
        except Exception as e:
            print(e)

    def toggle_move_overlay(self):
        self.visor.movible = not self.visor.movible
        status = "DESBLOQUEADO" if self.visor.movible else "BLOQUEADO"
        bg_col = self.color_tema if self.visor.movible else "#222"
        self.btn_move.config(text=f" MOVER INDICADOR: {status} ", bg=bg_col)

    def alternar_avatar_completo(self):
        if self.visor.root.winfo_viewable():
            self.visor.root.withdraw()
            self.btn_avatar.config(text=" MOSTRAR AVATAR ")
        else:
            self.visor.root.deiconify()
            self.btn_avatar.config(text=" OCULTAR AVATAR ")
        self.guardar_configuracion()

    def cerrar_sesion(self):
        """ Borra el perfil local y regresa al login """
        if os.path.exists(self.PROFILE_FILE):
            os.remove(self.PROFILE_FILE)
        self.visor.escucha_activa = False # Silenciar al salir
        self.mostrar_login_perfil()

    def cerrar_panel_y_limpiar(self):
        # Ocultar ventana (Segundo plano)
        self.window.withdraw()

    def iniciar_movimiento(self, event):
        self.offset_x = event.x_root - self.window.winfo_x()
        self.offset_y = event.y_root - self.window.winfo_y()

    def movimiento_ventana(self, event):
        x = event.x_root - self.offset_x
        y = event.y_root - self.offset_y
        self.window.geometry(f"+{x}+{y}")

    def ajustar_volumen(self, val): 
        pygame.mixer.music.set_volume(float(val) / 100)
    
    def insertar_mensaje(self, texto, remitente):
        self.chat_display.config(state='normal')
        tag = "usuario" if remitente == "usuario" else "blitzo"
        self.chat_display.insert(tk.END, f"\n{remitente.capitalize()}:\n{texto}\n", tag)
        self.chat_display.config(state='disabled'); self.chat_display.see(tk.END)
    
    def procesar_envio(self):
        msg = self.entry_msg.get().strip()
        if msg:
            # --- BLOQUE DE PRUEBA PARA ARDUINO ---
            test_msg = msg.strip().lower()
            if test_msg == "test arduino cli" or test_msg == "test arduino gui":
                self.insertar_mensaje(msg, "usuario")
                self.entry_msg.delete(0, tk.END)
                
                test_code = "void setup() { pinMode(LED_BUILTIN, OUTPUT); } void loop() { digitalWrite(LED_BUILTIN, HIGH); delay(200); digitalWrite(LED_BUILTIN, LOW); delay(800); }"
                
                if test_msg == "test arduino cli":
                    # ❗️ AJUSTA ESTOS VALORES para que coincidan con tu hardware
                    json_command = {
                        "tarea": "programar_arduino_cli",
                        "codigo": test_code,
                        "nombre_sketch": "TestCliBlink",
                        "board_fqbn": "arduino:avr:uno",  # Ejemplo: "arduino:avr:nano"
                        "port": "COM7"                   # Ejemplo: "COM7"
                    }
                else: # test_msg == "test arduino gui"
                    json_command = {
                        "tarea": "programar_arduino_gui",
                        "codigo": test_code,
                        "nombre_sketch": "TestGuiBlink"
                    }
                
                self.system_controller.execute_task(json_command)
                return # Detiene la ejecución normal del mensaje
            # --- FIN DEL BLOQUE DE PRUEBA ---
            
            self.insertar_mensaje(msg, "usuario"); self.entry_msg.delete(0, tk.END)
            
            if msg.lower().startswith("/theme"):
                parts = msg.lower().split(" ", 1)
                if len(parts) > 1:
                    theme_name = parts[1]
                    self.set_theme(theme_name)
                else:
                    self.insertar_mensaje(f"Uso: /theme [nombre_tema]. Temas: {', '.join(self.themes.keys())}", "blitzo")
                return

            if msg.lower() == "/help":
                ayuda = (
                    "PROTOCOLOS TÁCTICOS BLITZO:\n\n"
                    "🎤 ACTIVACIÓN: 'Hey Blitz', 'Blitz'\n"
                    "🎵 MÚSICA: 'Reproduce [canción]', 'Pausa', 'Siguiente'\n"
                    "📅 CALENDARIO: 'Agendar evento', 'Nuevo evento'\n"
                    "📝 NOTAS: 'Anota [texto]', 'Nueva nota'\n"
                    "🔄 MACROS: 'Ejecuta secuencia [nombre]'\n"
                    "🎨 TEMA: '/theme [nombre]'\n"
                    "🛑 CONTROL: 'Descansa', 'Cancelar'"
                )
                self.insertar_mensaje(ayuda, "blitzo")
                return

            threading.Thread(target=self.comunicacion_nucleo, args=(msg,), daemon=True).start()
    
    def comunicacion_nucleo(self, comando, desde_voz=False):
        """ 
        Envía la orden (y archivos si hay) al servidor Flask en una sola ráfaga.
        """
        self.visor.session_transcript += f"\nUsuario: {comando}"
        try:
            if desde_voz:
                self.window.after(0, lambda: self.insertar_mensaje(comando, "usuario"))

            # 1. Preparar la logística (Multipart)
            datos = {"orden": comando, "perfil": self.usuario_activo} # <--- FIRMA DEL COMANDANTE
            archivos = None
            
            # Si hay un archivo cargado, lo preparamos
            if hasattr(self, 'archivo_adjunto') and self.archivo_adjunto:
                archivos = {'archivo': open(self.archivo_adjunto, 'rb')}

            # 2. ÚNICA PETICIÓN: Enviamos todo junto
            # Usamos 'data' para el texto y 'files' para el archivo binario
            res = requests.post(f"{SERVER_URL}/blitzo_command", data=datos, files=archivos, timeout=60)
            
            # 3. Limpieza de suministros
            if archivos:
                archivos['archivo'].close() # Cerramos el archivo físicamente
                self.archivo_adjunto = None
                self.window.after(0, lambda: self.lbl_archivo.config(text=""))
                self.window.after(0, lambda: self.btn_adjuntar.config(bg="#222", fg=self.color_tema))

            # 4. Procesar Respuesta del Cerebro
            if res.status_code == 200:
                data = res.json() or {}
                respuesta_raw = data.get("respuesta", "...")
                self.visor.session_transcript += f"\nBlitzo: {respuesta_raw}"
                
                # Limpiar etiquetas
                respuesta_limpia = re.sub(r'\[.*?\]', '', respuesta_raw).strip()

                # Mostrar en Chat
                self.window.after(0, lambda: self.insertar_mensaje(respuesta_limpia, "blitzo"))
                
                # Reproducir Voz si es necesario
                if desde_voz:
                    threading.Thread(target=self.visor.reproducir_respuesta, args=(respuesta_limpia,), daemon=True).start()
                
                # Ejecutar acciones especiales (URLs, perfiles, etc.)
                accion = data.get("accion")
                if isinstance(accion, dict):
                    if accion.get("tipo") == "open_url":
                        webbrowser.open(accion.get("url"))
                    elif accion.get("tipo") == "cambio_perfil":
                        print(f"🔄 [SISTEMA]: Perfil detectado: {accion.get('perfil')}")
                    elif accion.get("tipo") == "file_transfer":
                        url = accion.get("url")
                        filename = accion.get("filename", "archivo")
                        self.mostrar_qr_descarga(url, filename)
                
                # Disparar evolución después de un chat de texto si la ventana no está ocupada
                if not self.visor.gemini_mic_active:
                    self.visor.trigger_personality_evolution()
            else:
                # Intentar leer el error detallado que manda el servidor
                try:
                    error_msg = res.json().get("mensaje", f"Error HTTP {res.status_code}")
                except:
                    error_msg = f"Error de enlace con el servidor central ({res.status_code})"
                self.window.after(0, lambda: self.insertar_mensaje(error_msg, "blitzo"))

        except Exception as e:
            print(f"[ERROR CORE]: {e}")
            self.window.after(0, lambda: self.insertar_mensaje("El núcleo no responde. Verifique conexión BILW.", "blitzo"))
        finally:
            if desde_voz:
                self.visor.ocupado = False

    def mostrar_qr_descarga(self, url, filename):
        """ Muestra un QR para descargar el archivo directamente al móvil """
        top = tk.Toplevel(self.window)
        top.title("TRANSFERENCIA DE ARCHIVO")
        top.geometry("400x450")
        top.config(bg="black")
        top.attributes("-topmost", True)
        
        # Centrar
        x = self.window.winfo_x() + (self.window.winfo_width() // 2) - 200
        y = self.window.winfo_y() + (self.window.winfo_height() // 2) - 225
        top.geometry(f"+{x}+{y}")
        
        tk.Label(top, text="ARCHIVO LISTO PARA DESCARGA", fg=self.color_tema, bg="black", font=("Consolas", 14, "bold"), wraplength=380).pack(pady=15)
        tk.Label(top, text=f"📄 {filename}", fg="white", bg="black", font=("Arial", 11)).pack()
        
        # QR Code
        qr_frame = tk.Frame(top, bg="white", padx=5, pady=5)
        qr_frame.pack(pady=20)
        
        try:
            # Usar API pública para generar QR (Solo se envía la URL local, no el archivo)
            res = requests.get("https://api.qrserver.com/v1/create-qr-code/", 
                               params={"size": "200x200", "data": url}, 
                               stream=True, timeout=5)
            if res.status_code == 200:
                img_data = io.BytesIO(res.content)
                pil_img = Image.open(img_data)
                tk_img = ImageTk.PhotoImage(pil_img)
                lbl_qr = tk.Label(qr_frame, image=tk_img, bg="white")
                lbl_qr.image = tk_img # Referencia
                lbl_qr.pack()
        except:
            tk.Label(qr_frame, text="[QR NO DISPONIBLE]", fg="red", bg="white").pack()
            
        tk.Label(top, text="Escanea con tu celular para descargar\ndesde la red local (WiFi).", fg="#888", bg="black", font=("Arial", 9)).pack(pady=5)
        
        ent_url = tk.Entry(top, bg="#222", fg=self.color_secundario, justify='center', bd=0, width=40)
        ent_url.insert(0, url)
        ent_url.pack(pady=5)
        
        tk.Button(top, text=" CERRAR ", bg="#333", fg="white", bd=0, command=top.destroy).pack(pady=10)

    def refrescar_notas(self):
            """ Consulta al servidor las notas guardadas y las muestra """
            try:
                res = requests.get(f"{SERVER_URL}/blitzo_keep", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    notas = res.json()
                    self.txt_notas.config(state='normal')
                    self.txt_notas.delete('1.0', tk.END)
                    
                    if not notas:
                        self.txt_notas.insert(tk.END, "No hay notas registradas.")
                    
                    for n in reversed(notas):
                        # Insertar texto de la nota
                        self.txt_notas.insert(tk.END, f"📌 [{n['fecha']}]\n   {n['contenido']}\n")
                        
                        # Crear botón de borrado
                        btn_del = tk.Button(self.txt_notas, text=" [ELIMINAR] ", bg="#330000", fg="red",
                                            font=("Consolas", 8, "bold"), bd=0, cursor="hand2",
                                            command=lambda x=n['id']: self.borrar_nota(x))
                        
                        self.txt_notas.window_create(tk.END, window=btn_del)
                        self.txt_notas.insert(tk.END, "\n" + "-"*40 + "\n")
                    
                    self.txt_notas.config(state='disabled')
            except:
                print("[ERROR]: No se pudieron cargar las notas.")

    def borrar_nota(self, id_nota):
        """ Envía la orden de eliminar nota al servidor """
        try:
            payload = {"id": id_nota, "perfil": self.usuario_activo}
            res = requests.post(f"{SERVER_URL}/delete_note", json=payload, timeout=5)
            if res.status_code == 200:
                self.refrescar_notas()
            else:
                print("Error al borrar nota en servidor.")
        except Exception as e:
            print(f"Error conexión borrar nota: {e}")

    def cargar_historial_inicial(self):
        """ Trae las memorias antiguas del servidor para no arrancar de cero """
        def cargar_en_thread():
            try:
                res = requests.get(f"{SERVER_URL}/get_history", params={"perfil": self.usuario_activo}, timeout=5)
                if res.status_code == 200:
                    historial = res.json().get("historial", [])
                    # Insertar mensajes en el thread principal para evitar problemas de UI
                    for entrada in historial:
                        self.window.after(0, lambda u=entrada['usuario']: self.insertar_mensaje(u, "usuario"))
                        self.window.after(0, lambda b=entrada['blitzo']: self.insertar_mensaje(b, "blitzo"))
                    print(f"[SISTEMA]: {len(historial)} registros de memoria recuperados.")
                    
                    # Habilitar el botón de cambio de modo tras 1 segundo de finalizar la carga
                    self.window.after(1000, self.habilitar_cambio_modo)
            except:
                print("[ADVERTENCIA]: No se pudo sincronizar el historial inicial.")
                # Habilitar igual en caso de fallo para no bloquear el sistema permanentemente
                self.window.after(1000, self.habilitar_cambio_modo)

        # Iniciar el thread
        thread = threading.Thread(target=cargar_en_thread, daemon=True)
        thread.start()

    def habilitar_cambio_modo(self):
        if hasattr(self, 'btn_toggle_mode') and self.btn_toggle_mode.winfo_exists():
            self.btn_toggle_mode.config(state='normal', fg=self.color_tema)

    def shutdown_completo(self):
        self.visor.terminar_todo()

    def mes_anterior(self):
        self.mes_visual -= 1
        if self.mes_visual < 1:
            self.mes_visual = 12
            self.anio_visual -= 1
        self.setup_calendario_visual()

    def mes_siguiente(self):
        self.mes_visual += 1
        if self.mes_visual > 12:
            self.mes_visual = 1
            self.anio_visual += 1
        self.setup_calendario_visual()

    def iniciar_centinela(self):
        def loop():
            while True:
                ahora = datetime.now()
                hora_actual = ahora.strftime("%H:%M")
                dia_actual = ahora.day
                
                try:
                    # El centinela usa el perfil activo en memoria
                    res = requests.get(f"{SERVER_URL}/blitzo_calendar", params={"perfil": self.usuario_activo}, timeout=5)
                    if res.status_code == 200:
                        for ev in res.json():
                            if ev['hora'] == hora_actual and int(ev['dia']) == dia_actual:
                                # Si coincide, Blitzo da la orden por voz
                                self.hablar_alerta(ev['mision'])
                except: pass
                time.sleep(60) # Revisar cada minuto

        threading.Thread(target=loop, daemon=True).start()

    def iniciar_poller_remoto(self):
        """ Revisa si el móvil ha enviado órdenes de código o archivos """
        def loop_poll():
            while True:
                try:
                    res = requests.get(f"{SERVER_URL}/blitzo_actions/poll_pc", params={"perfil": self.usuario_activo}, timeout=5)
                    if res.status_code == 200:
                        data = res.json()
                        if data.get("status") == "ok":
                            acciones = data.get("actions", [])
                            for accion in acciones:
                                if accion.get("type") == "arduino":
                                    mode = accion.get("mode", "open")
                                    filename = accion.get("filename") # Puede ser None
                                    print(f"[REMOTO] Acción Arduino: {mode}")
                                    
                                    if mode == "upload":
                                        # Modo: Subir a la placa directamente
                                        # self.visor.reproducir_respuesta("Entendido. Subiendo código a la placa Arduino.")
                                        self.system_controller.program_arduino_cli(accion["code"], filename, "arduino:avr:uno", self.joystick_port)
                                        
                                    elif mode == "create":
                                        # Modo: Solo crear archivo (escribir ruta en chat)
                                        path = self.system_controller._save_arduino_code(accion["code"], filename)
                                        if path:
                                            self.window.after(0, lambda p=path: self.insertar_mensaje(f"📁 Archivo creado en: {p}", "blitzo"))
                                            # self.visor.reproducir_respuesta("Archivo de código creado correctamente.")
                                            
                                    else: # mode == "open" (Por defecto)
                                        # Modo: Crear y Abrir IDE
                                        # self.visor.reproducir_respuesta("Generando código y abriendo entorno.")
                                        self.system_controller.crear_y_abrir_arduino_ide(accion["code"], filename)
                                        
                                elif accion.get("type") == "cursor":
                                    print(f"[REMOTO] Creando archivo {accion['filename']}")
                                    self.system_controller.crear_y_abrir_cursor(accion["filename"], accion["content"])
                                    # self.visor.reproducir_respuesta(f"Abriendo {accion['filename']} en Cursor.")
                                
                                # --- LÓGICA CORREGIDA PARA BÚSQUEDA DE ARCHIVOS ---
                                elif accion.get("type") == "search_file":
                                    query = accion.get("query")
                                    print(f"[REMOTO] Búsqueda delegada. Buscando localmente: {query}")
                                    
                                    # 1. El cliente busca en su propio sistema de archivos.
                                    real_path = smart_find_path(query)
                                    
                                    if not real_path:
                                        print(f"[REMOTO] Archivo no encontrado localmente: {query}")
                                        continue

                                    try:
                                        # --- NUEVA LÓGICA: Activar puente bajo demanda ---
                                        ensure_puente_directo()

                                        direct_url = "Error_Ngrok_PC"
                                        if CLIENT_NGROK_URL:
                                            encoded_path = urllib.parse.quote(real_path)
                                            direct_url = f"{CLIENT_NGROK_URL}/direct_download?path={encoded_path}"
                                        else:
                                            print("[REMOTO] No se pudo crear el túnel Ngrok. Abortando transferencia.")
                                            continue
                                        
                                        action_payload = {
                                            "tipo": "file_transfer",
                                            "url": direct_url, # Enlace directo al PC
                                            "filename": os.path.basename(real_path),
                                        }
                                        post_payload = {
                                            "perfil": self.usuario_activo, 
                                            "action": action_payload,
                                            "target": "mobile" # <--- ESTO ES LA CLAVE: ENVIAR AL MÓVIL
                                        }
                                        
                                        # 3. Publicamos la acción con la ruta encontrada para que el móvil la reciba.
                                        requests.post(f"{SERVER_URL}/blitzo_actions/post", json=post_payload, timeout=10)
                                        print(f"[REMOTO] Ruta de '{os.path.basename(real_path)}' enviada al núcleo para generar enlace.")
                                    except Exception as e:
                                        print(f"Error posteando acción de archivo encontrado: {e}")
                except: pass
                time.sleep(3) # Revisar cada 3 segundos
        threading.Thread(target=loop_poll, daemon=True).start()

    def adjuntar_archivo(self):        
        ruta = filedialog.askopenfilename(
            title="Seleccionar archivo para Blitzo",
            filetypes=[("Documentos e Imágenes", "*.pdf *.png *.jpg *.jpeg *.txt")]
        )
        if ruta:
            self.archivo_adjunto = ruta
            nombre_file = os.path.basename(ruta)
            self.lbl_archivo.config(text=f"📂 Archivo cargado: {nombre_file}") # Muestra el nombre
            self.btn_adjuntar.config(bg="#ff6600", fg="black")

def ejecutar_orden_sin_panel(app, comando):
    """ Protocolo BILW para procesar órdenes cuando el Comandante no tiene el HUB abierto """
    try:
        # Usamos el perfil cargado en el overlay
        res = requests.post(f"{SERVER_URL}/blitzo_command", data={"orden": comando, "perfil": app.perfil_actual}, timeout=60)
        if res.status_code == 200:
            respuesta_raw = res.json().get("respuesta", "...")
            respuesta_limpia = re.sub(r'\[.*?\]', '', respuesta_raw).strip()
            # Blitzo responde por voz directamente
            # app.reproducir_respuesta(respuesta_limpia)
            
            # Si la orden era abrir algo, lo hacemos
            if res.json().get("accion", {}).get("tipo") == "open_url":
                webbrowser.open(res.json()["accion"]["url"])
    except Exception as e:
        print(f"[FALLO DE ENLACE]: {e}")
    finally:
        app.ocupado = False


# ... (código existente del BlitzoSettings) ...

# -----------------------------------------------------------------------------
# MÓDULO DE CONTROL DE SISTEMA PARA ARDUINO (BLITZO)
# -----------------------------------------------------------------------------
class SystemController:
    """
    Gestiona tareas de bajo nivel como control de archivos, automatización de GUI
    y ejecución de comandos de terminal para la automatización de Arduino.
    
    CÓMO INTEGRAR:
    1. En el __init__ de tu clase BlitzoSettings, crea una instancia:
       self.system_controller = SystemController(app_controller=self)

    2. Desde cualquier método en BlitzoSettings (o donde lo necesites), puedes llamar a sus funciones:
       json_comando = '{"tarea": "programar_arduino_cli", "codigo": "void setup() {}", "board_fqbn": "arduino:avr:uno", "port": "COM3"}'
       self.system_controller.execute_task(json_comando)
    """
    def __init__(self, app_controller=None):
        """
        Inicializa el controlador.

        Args:
            app_controller: Instancia del controlador principal (BlitzoSettings)
                            para poder enviar mensajes de feedback a la UI.
        """
        self.app = app_controller
        self.arduino_cli_path = self._find_executable("arduino-cli.exe")
        self.arduino_ide_path = self._find_executable("Arduino IDE.exe") or \
                                self._find_executable("arduino.exe") or \
                                self._find_executable("arduino_debug.exe") 
        self.cursor_path = self._find_executable("Cursor.exe") # Buscar Cursor

        self._log("Controlador de sistema inicializado.", "info")

    def _log(self, message, level="info"):
        """Envia un mensaje al panel de control de Blitzo si está disponible."""
        print(f"[SystemController] {level.upper()}: {message}")
        if self.app and hasattr(self.app, "insertar_mensaje") and hasattr(self.app, 'window') and self.app.window.winfo_exists():
            prefix = "[CONTROLADOR]: "
            if level == "error":
                prefix = "[ERROR]: "
            elif level == "success":
                prefix = "[ÉXITO]: "
            
            self.app.window.after(0, self.app.insertar_mensaje, f"{prefix}{message}", "blitzo")

    def _find_executable(self, name):
        """Busca un ejecutable en el PATH y en rutas comunes de Windows."""
        # 1. Buscar primero en directorios locales (Script y Datos Usuario)
        local_paths = [
            os.path.dirname(os.path.abspath(__file__)),
            get_user_data_dir()
        ]
        for path in local_paths:
            full_path = os.path.join(path, name)
            if os.path.isfile(full_path):
                return full_path

        # 2. Buscar en PATH del sistema
        executable_path = shutil.which(name)
        if executable_path:
            return executable_path
        
        # 3. Buscar en rutas comunes
        common_paths = [
            os.path.join(os.environ.get("ProgramFiles", ""), "Arduino"),
            os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Arduino"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Arduino15"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Arduino IDE", "resources", "app", "lib", "backend", "resources"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Arduino IDE"), # Nueva ruta para Arduino IDE 2.x
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "cursor"), # Ruta típica de Cursor
        ]
        for path in common_paths:
            full_path = os.path.join(path, name)
            if os.path.isfile(full_path):
                return full_path
        return None

    def _get_arduino_sketches_dir(self):
        """Obtiene/Crea un directorio para guardar los sketches de Arduino."""
        sketches_dir = os.path.join(get_user_data_dir(), "arduino_sketches")
        if not os.path.exists(sketches_dir):
            try:
                os.makedirs(sketches_dir)
            except OSError as e:
                self._log(f"No se pudo crear el directorio de sketches: {e}", "error")
                return None
        return sketches_dir

    def _save_arduino_code(self, code, sketch_name):
        """
        Guarda el código C++ en un archivo .ino dentro de una carpeta con el mismo nombre.
        Esto es requerido por el Arduino CLI.

        Returns:
            Ruta a la carpeta del sketch o None si falla.
        """
        base_dir = self._get_arduino_sketches_dir()
        if not base_dir:
            return None

        # Si no viene nombre, generamos uno. Si viene, lo usamos.
        if not sketch_name:
            sketch_name = f"BlitzoSketch_{int(time.time())}"

        sketch_folder_name = re.sub(r'[\\/*?:"<>|]', "", os.path.splitext(sketch_name)[0])
        sketch_path = os.path.join(base_dir, sketch_folder_name)
        
        if not os.path.exists(sketch_path):
            os.makedirs(sketch_path)

        file_path = os.path.join(sketch_path, f"{sketch_folder_name}.ino")

        try:
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(code)
            self._log(f"Código guardado en: {file_path}", "info")
            return sketch_path
        except IOError as e:
            self._log(f"Error al guardar el archivo .ino: {e}", "error")
            return None

    def execute_task(self, task_json):
        """
        Punto de entrada principal. Parsea un JSON y ejecuta la tarea correspondiente.
        Este es el "Traductor de JSON".
        """
        try:
            # Si es un string, lo cargamos como JSON. Si ya es un dict, lo usamos.
            if isinstance(task_json, str):
                task = json.loads(task_json)
            else:
                task = task_json
        except json.JSONDecodeError:
            self._log(f"JSON inválido recibido: {task_json}", "error")
            return

        action = task.get("tarea")
        code = task.get("codigo")
        sketch_name = task.get("nombre_sketch", f"BlitzoSketch_{int(time.time())}")
        
        board_fqbn = task.get("board_fqbn")
        port = task.get("port")

        if not action or not code:
            self._log("La tarea en JSON debe incluir 'tarea' y 'codigo'.", "error")
            return

        if action == "programar_arduino_cli":
            if not board_fqbn or not port:
                self._log("Para 'programar_arduino_cli', se requieren 'board_fqbn' y 'port'.", "error")
                return
            threading.Thread(target=self.program_arduino_cli, args=(code, sketch_name, board_fqbn, port), daemon=True).start()
            
        elif action == "programar_arduino_gui":
            threading.Thread(target=self.program_arduino_gui, args=(code, sketch_name), daemon=True).start()

        elif action == "guardar_codigo":
            self._save_arduino_code(code, sketch_name)

        else:
            self._log(f"Tarea desconocida: '{action}'", "error")

    def program_arduino_cli(self, code, sketch_name, board_fqbn, port):
        """Compila y sube código usando el Arduino CLI (método recomendado)."""
        self._log("Iniciando programación con Arduino CLI.", "info")
        
        # 1. Liberar puerto si está en uso por Blitzo
        if self.app and hasattr(self.app, 'pausar_arduino'):
            self.app.pausar_arduino()
            time.sleep(2) # Espera técnica para que Windows libere el recurso
        
        try:
            if not self.arduino_cli_path:
                self._log("Arduino CLI no encontrado. Verifica que esté en el PATH o en una ruta estándar.", "error")
                return

            sketch_path = self._save_arduino_code(code, sketch_name)
            if not sketch_path:
                return

            self._log(f"Compilando sketch para placa {board_fqbn}...", "info")
            compile_cmd = [self.arduino_cli_path, "compile", "--fqbn", board_fqbn, sketch_path, "--warnings", "none"]
            
            try:
                result = subprocess.run(compile_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
                self._log("Compilación exitosa.", "info")
            except subprocess.CalledProcessError as e:
                self._log(f"Error durante la compilación: {e.stderr}", "error")
                return
            except FileNotFoundError:
                self._log(f"No se encontró el ejecutable: {self.arduino_cli_path}", "error")
                return

            self._log(f"Subiendo sketch al puerto {port}...", "info")
            upload_cmd = [self.arduino_cli_path, "upload", "-p", port, "--fqbn", board_fqbn, sketch_path, "--verify"]

            try:
                result = subprocess.run(upload_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW)
                self._log("¡Código subido a la placa con éxito!", "success")
            except subprocess.CalledProcessError as e:
                self._log(f"Error durante la subida del código: {e.stderr}", "error")
            except FileNotFoundError:
                self._log(f"No se encontró el ejecutable: {self.arduino_cli_path}", "error")
        
        finally:
            # 2. Reclamar el puerto para Blitzo
            if self.app and hasattr(self.app, 'reanudar_arduino'):
                self._log("Reconectando sensores...", "info")
                self.app.reanudar_arduino()

    def crear_y_abrir_cursor(self, filename, content):
        """ Crea un archivo y lo abre con el editor Cursor """
        try:
            workspace = os.path.join(get_user_data_dir(), "BlitzoWorkspace")
            if not os.path.exists(workspace): os.makedirs(workspace)
            
            full_path = os.path.join(workspace, filename)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)
            
            self._log(f"Archivo creado: {full_path}", "success")
            
            # Los .txt siempre con Bloc de Notas por orden del Comandante
            if filename.lower().endswith(".txt"):
                editor = "notepad.exe"
            else:
                editor = self.cursor_path if self.cursor_path else "notepad.exe"
                
            subprocess.Popen([editor, full_path])
            
        except Exception as e:
            self._log(f"Error creando archivo: {e}", "error")

    def program_arduino_gui(self, code, sketch_name):
        """Abre el Arduino IDE, pega el código y lo sube usando automatización de GUI."""
        self._log("Iniciando programación con GUI (método frágil).", "info")
        
        if not PYAUTOGUI_AVAILABLE:
            self._log("'pyautogui' y 'pyperclip' no están instalados.", "error")
            return
        if not self.arduino_ide_path:
            self._log("Arduino IDE no encontrado. No se puede abrir.", "error")
            return
        
        # 1. Liberar puerto
        if self.app and hasattr(self.app, 'pausar_arduino'):
            self.app.pausar_arduino()
            time.sleep(2)

        try:
            try:
                self._log(f"Abriendo {self.arduino_ide_path}...", "info")
                os.startfile(self.arduino_ide_path)
                time.sleep(15)

                ide_window = pyautogui.getWindowsWithTitle("Arduino")
                if not ide_window:
                    self._log("No se pudo encontrar la ventana del Arduino IDE.", "error")
                    return
                
                ide_window[0].activate()
                ide_window[0].maximize()
                time.sleep(1)

                self._log("Automatizando el pegado de código...", "info")
                pyautogui.hotkey('ctrl', 'n')
                time.sleep(4)
                pyautogui.hotkey('ctrl', 'a')
                pyautogui.press('delete')
                time.sleep(0.5)
                pyperclip.copy(code)
                pyautogui.hotkey('ctrl', 'v')
                time.sleep(1)

                self._log("Enviando comando de subida (Ctrl+U)...", "info")
                pyautogui.hotkey('ctrl', 'u')
                
                self._log("Secuencia GUI completada. Monitorea el IDE.", "success")
            except Exception as e:
                self._log(f"Ocurrió un error inesperado durante la automatización GUI: {e}", "error")
        finally:
            # 2. Reclamar puerto
            if self.app and hasattr(self.app, 'reanudar_arduino'):
                self._log("Reconectando sensores...", "info")
                self.app.reanudar_arduino()

    def crear_y_abrir_arduino_ide(self, code, sketch_name=None):
        """ Guarda el código y abre el Arduino IDE (Estilo Cursor) """
        if not sketch_name: # Si la IA no dio nombre, generamos uno
            sketch_name = f"BlitzoSketch_{int(time.time())}"
            
        # 1. Guardar respetando la estructura de carpetas de Arduino
        sketch_folder = self._save_arduino_code(code, sketch_name)
        
        if sketch_folder:
            # El archivo principal .ino tiene el mismo nombre que la carpeta
            ino_path = os.path.join(sketch_folder, f"{os.path.basename(sketch_folder)}.ino")
            self._log(f"Abriendo Arduino IDE: {ino_path}", "success")
            
            # 2. Abrir
            if self.arduino_ide_path and os.path.exists(self.arduino_ide_path):
                subprocess.Popen([self.arduino_ide_path, ino_path])
            else:
                # Fallback: Intentar que Windows lo abra por asociación
                try:
                    os.startfile(ino_path)
                except Exception as e:
                    self._log(f"No se pudo abrir el IDE: {e}", "error")

if __name__ == "__main__":
    visor = BlitzoOverlay()
    print("[SISTEMA]: Centinela en posición. Esperando órdenes.")
    visor.root.mainloop()