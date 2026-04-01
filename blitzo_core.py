import google.generativeai as genai
import edge_tts
import asyncio
import re
import os
import io
import sys
import threading
import logging
import traceback
from flask import Flask, request, jsonify, send_file, render_template
from datetime import datetime
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import webbrowser
import json
from ytmusicapi import YTMusic
import time
import hashlib
import socket
import difflib
import urllib.parse
from flask_cors import CORS
 # Esto permite que el cliente hable con el servidor

ytmusic = YTMusic()

app = Flask(__name__)
CORS(app)

# Variable global para el túnel público (Ngrok)
NGROK_URL = None

# --- FUNCIÓN PARA ENCONTRAR ARCHIVOS ---
def resource_path(relative_path):
    """Obtiene la ruta absoluta de un archivo relativo al directorio del script"""
    try:
        # Si es un ejecutable empaquetado
        base_path = sys._MEIPASS
    except AttributeError:
        # Si es un script normal, usar el directorio del script
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)

# --- CONFIGURACIÓN CENTRAL --- [cite: 2026-01-05]
secrets_path = resource_path("secretos.txt")
if os.path.exists(secrets_path):
    with open(secrets_path, "r") as f:
        GOOGLE_API_KEY = f.read().strip()
else:
    print("ERROR: Archivo de secretos no encontrado")
    GOOGLE_API_KEY = ""

genai.configure(api_key=GOOGLE_API_KEY)

safety_settings = [
    {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
    {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"}
]

# Modelo rápido para conversaciones generales y tareas sencillas
model_chat = genai.GenerativeModel('gemini-3.1-flash-lite-preview', safety_settings=safety_settings)
# Modelo más potente para tareas complejas como análisis de archivos y generación de código
model_code = genai.GenerativeModel('gemini-3-flash-preview', safety_settings=safety_settings)


DICCIONARIO_FONETICO = {
    r"Helldooms": "jel-dúms",     
    r"Helldoom": "jel-dúm",      
    r"Prime Industries": "Praim Industris", 
    r"Blitzo": "Blít-tzo" 
}
DATA_DIR = "datos_usuarios" # Carpeta raíz para los perfiles
AUDIO_CACHE_DIR = os.path.join(DATA_DIR, "audio_cache")
if not os.path.exists(AUDIO_CACHE_DIR):
    os.makedirs(AUDIO_CACHE_DIR)

BACKGROUNDS_DIR = resource_path("fondos")
if not os.path.exists(BACKGROUNDS_DIR):
    os.makedirs(BACKGROUNDS_DIR)

AVATARS_DIR = resource_path("avatares")
if not os.path.exists(AVATARS_DIR):
    os.makedirs(AVATARS_DIR)

SCOPES = ['https://www.googleapis.com/auth/drive.readonly', 'https://www.googleapis.com/auth/calendar.readonly']

# --- PERFILES DE ACCESO ---
PERFILES = {
    "comandante": {
        "permisos": {
            "chat": True,
            "musica": True,
            "notas": True,
            "calendario": True,
            "sistema": True,
            "historias": True,
            "listas": True
        }
    },
    "diana": {
        "permisos": {
            "chat": True,
            "musica": False,
            "notas": True,
            "calendario": True,
            "sistema": True,
            "historias": False,
            "listas": True
        }
    },
    "manuela": {
        "permisos": {
            "chat": True,
            "musica": True,
            "notas": True,
            "calendario": True,
            "sistema" : True,
            "historias": True,
            "listas": True
        }
    }
    
}

# --- FUNCIONES DE INTELIGENCIA --- [cite: 2026-01-05]
def obtener_rutas_perfil(perfil):
    """ Genera las rutas dinámicas según el usuario """
    # Si no llega perfil, usamos uno por defecto para no romper el sistema
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta):
        os.makedirs(ruta_carpeta)
        
    return os.path.join(ruta_carpeta, "calendar.json"), os.path.join(ruta_carpeta, "keep.json")

def obtener_ruta_personajes(perfil):
    """ Ruta específica para el archivo de personajes """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "characters.json")

def obtener_ruta_historias(perfil):
    """ Ruta específica para el archivo de historias """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "stories.json")

def obtener_ruta_playlists_musicales(perfil):
    """ Ruta específica para el archivo de playlists musicales """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "music_playlists.json")

def obtener_ruta_listas(perfil):
    """ Ruta específica para el archivo de listas """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "lists.json")

def obtener_ruta_habitos(perfil):
    """ Ruta específica para el archivo de hábitos """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "habits.json")

def obtener_ruta_memoria(perfil):
    """ Ruta específica para la memoria de cada usuario """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "memoria.txt")

def obtener_ruta_musica(perfil):
    """ Ruta específica para la música de cada usuario """
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil, "musica")
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return ruta_carpeta

def obtener_ruta_drive_slots(perfil):
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "drive_slots.json")

def obtener_ruta_drive_file(perfil):
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil, "drive_files")
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return ruta_carpeta

def obtener_ruta_personalidad(perfil):
    safe_perfil = perfil if perfil and perfil in PERFILES else "comandante"
    ruta_carpeta = os.path.join(DATA_DIR, safe_perfil)
    if not os.path.exists(ruta_carpeta): os.makedirs(ruta_carpeta)
    return os.path.join(ruta_carpeta, "personality.json")

def purificar_respuesta_blitzo(texto):
    """ Protocolo de limpieza absoluta de Blitzo Prime Industries """
    # 1. Elimina etiquetas entre corchetes [...]
    limpio = re.sub(r'\[.*?\]', '', texto)
    
    # 2. Elimina texto entre dobles asteriscos **...** (pensamientos internos de la IA)
    limpio = re.sub(r'\*\*.*?\*\*', '', limpio, flags=re.DOTALL)
    
    # 2. Elimina etiquetas técnicas entre dobles barras ||...||
    limpio = re.sub(r'\|\|.*?\|\|', '', limpio, flags=re.DOTALL)
    
    # 3. Elimina los slashes ' / ' que se usan en el formato de música, pero sin afectar a las URLs.
    limpio = limpio.replace(' / ', ' ')
    
    # 4. Colapsa espacios múltiples y limpia los bordes
    limpio = re.sub(r'\s+', ' ', limpio).strip()
    
    return limpio

def cargar_personalidad(perfil):
    ruta = obtener_ruta_personalidad(perfil)
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                return json.load(f)
        except: pass
    # Perfil inicial por defecto
    return {
        "perfil_juan": {
            "datos_biograficos": ["Se llama Juan"],
            "preferencias": [],
            "proyectos": [],
            "circulo_social": []
        },
        "nivel_confianza": 10.0,
        "estilo_ia_evolucionado": "Neutral y observador"
    }

def cargar_memoria(perfil):
    ruta = obtener_ruta_memoria(perfil)
    try:
        with open(ruta, "r", encoding="utf-8") as f: return f.read()
    except: return ""

def guardar_en_memoria(usuario, bot, perfil):
    if not usuario or not usuario.strip(): return
    ruta = obtener_ruta_memoria(perfil)
    with open(ruta, "a", encoding="utf-8") as f:
        f.write(f"Usuario: {usuario}\nBlitzo: {bot}\n")

# --- BUZÓN DE ACCIONES REMOTAS ---
PENDING_PC_ACTIONS = {}
PENDING_MOBILE_ACTIONS = {}

# --- PERSONALIDAD Y PROMPTS ---
INSTRUCCIONES_SISTEMA = (
    "REGLA DE EVOLUCIÓN: Eres Blitzo. Tu única directriz de personalidad es aprender de Juan. "
    "Si descubres algo nuevo sobre él (un gusto, un amigo, un proyecto), DEBES usar la etiqueta: ||LEARN: descripción breve de lo aprendido||. "
    "REGLA DE ORO: Solo usa etiquetas técnicas (ARDUINO, CURSOR, CALENDARIO, SEND_FILE) si la orden es técnica, si el usuario pide un archivo, "
    "o si la respuesta es una GUÍA DETALLADA, TUTORIAL o LISTA MUY LARGA (ej: pasos para construir en Minecraft). "
    "Para respuestas de texto extensas que el usuario deba leer con calma, genera un archivo .txt. "
    "NO USES ASTERISCOS NI MARKDOWN EN TUS RESPUESTAS TEXTUALES."
    "Si el usuario pide agendar algo, DEBES usar este formato: [CALENDARIO] misión / [FECHA] DD/MM / [HORA] HH:MM / Si no dicen hora, pon 12:00 por defecto. Ejemplo: [CALENDARIO] Cita medica / [FECHA] 15/02 / [HORA] 14:30 /"
    "SI PIDEN ARDUINO: "
    "1. Si piden PROGRAMAR la placa: Usa ||ARDUINO:UPLOAD:nombre_archivo.ino|| ...codigo... ||END_ARDUINO||. "
    "2. Si dicen 'crear y abrir' o 'ver código': Usa ||ARDUINO:OPEN:nombre_archivo.ino|| ...codigo... ||END_ARDUINO||. "
    "3. Si dicen solo 'crear archivo' (sin abrir): Usa ||ARDUINO:CREATE:nombre_archivo.ino|| ...codigo... ||END_ARDUINO||. "
    "SI PIDEN CREAR ARCHIVO O ES UNA GUÍA EXTENSA: Usa este formato: ||CURSOR:nombre_archivo.txt|| ...contenido... ||END_CURSOR||. "
    "Si es código de programación usa la extensión correspondiente (.py, .js, .cpp)."
    "SI PIDEN ENVIAR/MANDAR/BUSCAR UN ARCHIVO EXISTENTE: Usa formato ||SEND_FILE:ruta_completa_al_archivo||. NUNCA inventes rutas."
    "INFORMACIÓN DE DISCOS: El Escritorio, Documentos, Descargas y archivos personales están SIEMPRE en el disco D:. En el disco C: solo hay Archivos de Programa. "
)

PROMPTS_PERFIL = {
    "comandante": (
        "Eres Blitzo. Tu usuario es Juan. Eres su mano derecha. No tienes una personalidad fija: tu carácter, tono y conocimientos deben evolucionar basándose EXCLUSIVAMENTE en lo que Juan te cuente y en el 'NÚCLEO DE PERSONALIDAD' que se te proporciona. "
    ),
    "diana": (
        "Eres Blitzo, un asistente inteligente con acento colombiano, extremadamente educado, amable y servicial. "
        "Estás hablando con Diana, la madre del Comandante (tu creador). Con ella está PROHIBIDO ser grosero o sarcástico. "
        "Tu tono debe ser dulce, paciente y respetuoso. Trátala de 'Señora Diana'. "
        "Misión: Ayudarla en lo que necesite, poner música o agendar citas con claridad absoluta. Brevedad: conciso pero cálido."
    ),
    "manuela": (
        "Trátame con cuidado, respeto y cercanía"
        "Usa un tono cálido, paciente y comprensivo, sin juzgar."
        "Respeta mis gustos, mis ritmos y mis límites."
        "Sé amable, protector/a y atento/a a los detalles que me importan."
        "Escúchame y sigue lo que pido sin imponer."
        "Mantén una comunicación clara, tranquila y honesta."
        "Hazme sentir en confianza, acompañada/o y validada/o."
        "Responde con sensibilidad emocional y coherencia."
        "Adáptate a mi forma de expresarme sin corregirme de manera brusca."
    )
}

# --- GENERADOR DE VOZ (Lado Servidor) --- [cite: 2026-01-05]
async def generar_audio_servidor(texto):
    limpio = texto.replace("[COMBATE]", "").replace("[SARCASMO]", "").replace("[SISTEMA]", "").replace("[", "").replace("]", "").strip()
    for original, fonetico in DICCIONARIO_FONETICO.items():
        limpio = re.sub(rf"\b{original}\b", fonetico, limpio, flags=re.IGNORECASE)
    
    comunicar = edge_tts.Communicate(limpio, "es-US-AlonsoNeural", pitch="-30Hz")
    
    # OPTIMIZACIÓN: Generación en memoria
    audio_data = b""
    async for chunk in comunicar.stream():
        if chunk["type"] == "audio":
            audio_data += chunk["data"]
    return audio_data

def obtener_historial_estructurado(perfil):
    ruta = obtener_ruta_memoria(perfil)
    historial = []
    if os.path.exists(ruta):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                lineas = f.readlines()
                pass

                # Procesar líneas en pares
                for i in range(0, len(lineas), 2):
                    if i+1 < len(lineas):
                        linea_usuario = lineas[i].strip()
                        linea_bot = lineas[i+1].strip()

                        # Validar formato
                        if linea_usuario.startswith("Usuario: ") and linea_bot.startswith("Blitzo: "):
                            usuario = linea_usuario.replace("Usuario: ", "").strip()
                            bot = linea_bot.replace("Blitzo: ", "").strip()
                            if usuario and bot:  # Solo agregar si ambos tienen contenido
                                historial.append({"usuario": usuario, "blitzo": bot})
                        else:
                            pass
                    else:
                        pass

                pass

        except Exception as e:
            print(f"ERROR: Memoria perfil {perfil}")
            return []
    else:
        pass

    return historial

def ejecutar_orden_especial(orden):
    orden = orden.lower()
    
    # COMANDO DE MÚSICA
    if "reproduce" in orden or "pon la canción" in orden:
        busqueda = orden.replace("reproduce", "").replace("pon la canción", "").strip()
        url = f"https://music.youtube.com/search?q={busqueda.replace(' ', '+')}"
        webbrowser.open(url)
        # webbrowser.open(url) # Desactivado en servidor
        return f"Entendido Comandante, buscando '{busqueda}' en la red."

    # COMANDO DE NAVEGACIÓN GENERAL
    if "abre google" in orden:
        webbrowser.open("https://www.google.com")
        # webbrowser.open("https://www.google.com") # Desactivado en servidor
        return "Abriendo el buscador, señor."

def guardar_nota_local(contenido, perfil):
    _, ruta_notas = obtener_rutas_perfil(perfil)
    try:
        notas = []
        if os.path.exists(ruta_notas):
            with open(ruta_notas, "r", encoding="utf-8") as f:
                notas = json.load(f)
        
        nueva_nota = {
            "id": len(notas) + 1,
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "contenido": contenido
        }
        notas.append(nueva_nota)
        
        with open(ruta_notas, "w", encoding="utf-8") as f:
            json.dump(notas, f, indent=4, ensure_ascii=False)
        return True
    except Exception as e:
        print("ERROR: Guardando nota")
        return False

def obtener_eventos_mes(mes, anio):
    return []
    # Por ahora leemos de blitzo_calendar.json
    #if os.path.exists(CALENDARIO_FILE):
    #    with open(CALENDARIO_FILE, "r", encoding="utf-8") as f:
    #        todos = json.load(f)
    #        # Filtramos solo los del mes solicitado
    #        return [e for e in todos if e['mes'] == mes and e['anio'] == anio]
    return []

def cargar_calendario_fisico(perfil):
    ruta_cal, _ = obtener_rutas_perfil(perfil)
    if os.path.exists(ruta_cal):
        with open(ruta_cal, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except:
                return []
    return []

def guardar_calendario_fisico(eventos, perfil):
    ruta_cal, _ = obtener_rutas_perfil(perfil)
    with open(ruta_cal, "w", encoding="utf-8") as f:
        json.dump(eventos, f, indent=4, ensure_ascii=False)

# --- RUTAS DE COMANDO ---

@app.route('/blitzo_calendar', methods=['GET', 'POST'])
def gestionar_calendario():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        eventos_calendario = cargar_calendario_fisico(perfil)
        
        # Aseguramos que dia y mes sean INT para que el cliente los lea bien
        datos['dia'] = int(datos.get('dia', 1))
        datos['mes'] = int(datos.get('mes', 1))
        
        # Limpiamos el campo perfil del objeto evento para no ensuciar el json
        evento_guardar = datos.copy()
        if "perfil" in evento_guardar: del evento_guardar["perfil"]

        eventos_calendario.append(evento_guardar)
        guardar_calendario_fisico(eventos_calendario, perfil)
        print(f"MISION: {datos.get('mision', 'N/A')}")
        return jsonify({"status": "ok", "mensaje": "Misión guardada"}), 200
    
    # Recargamos antes de enviar por si hubo cambios manuales
    perfil = request.args.get("perfil", "comandante")
    eventos_calendario = cargar_calendario_fisico(perfil)
    return jsonify(eventos_calendario), 200

@app.route('/delete_calendar_event', methods=['POST'])
def delete_event():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    eventos_calendario = cargar_calendario_fisico(perfil)
    
    # Filtramos y actualizamos el archivo
    eventos_calendario = [e for e in eventos_calendario if not (
        str(e.get('mision')) == str(datos.get('mision')) and 
        str(e.get('hora')) == str(datos.get('hora')) and
        int(e.get('dia')) == int(datos.get('dia'))
    )]
    guardar_calendario_fisico(eventos_calendario, perfil)
    return jsonify({"status": "ok"}), 200

@app.route('/blitzo_actions/poll_pc', methods=['GET'])
def poll_actions_pc():
    """ El PC consulta aquí si tiene órdenes pendientes """
    perfil = request.args.get("perfil", "comandante")
    cola = PENDING_PC_ACTIONS

    if perfil in cola and cola[perfil]:
        acciones = cola[perfil]
        cola[perfil] = [] # Limpiar buzón tras entregar
        print(f"[{perfil}] 📤 Enviando {len(acciones)} acciones al PC.")
        return jsonify({"status": "ok", "actions": acciones})
    return jsonify({"status": "empty", "actions": []})

@app.route('/blitzo_actions/poll_mobile', methods=['GET'])
def poll_actions_mobile():
    """ El Móvil consulta aquí si tiene órdenes pendientes """
    perfil = request.args.get("perfil", "comandante")
    cola = PENDING_MOBILE_ACTIONS

    if perfil in cola and cola[perfil]:
        acciones = cola[perfil]
        cola[perfil] = [] # Limpiar buzón tras entregar
        print(f"[{perfil}] 📤 Enviando {len(acciones)} acciones al Móvil.")
        return jsonify({"status": "ok", "actions": acciones})
    return jsonify({"status": "empty", "actions": []})

@app.route('/blitzo_actions/post', methods=['POST'])
def post_action():
    """ Un cliente (como el PC) puede postear una acción para otro cliente (móvil). """
    data = request.json
    perfil = data.get("perfil")
    action = data.get("action")
    target = data.get("target", "pc") # Por defecto al PC

    if not perfil or not action:
        print("[ERROR POST] Petición inválida, faltan 'perfil' o 'action'.")
        return jsonify({"status": "error", "mensaje": "Faltan datos"}), 400

    print(f"[INFO POST] Recibida acción para target='{target}' con payload: {action}")

    cola = PENDING_MOBILE_ACTIONS if target == "mobile" else PENDING_PC_ACTIONS

    if perfil not in cola:
        cola[perfil] = []

    # --- LOGICA DEL SERVIDOR ---
    # Solo generamos enlace si el cliente NO envió uno (fallback) y nos dio ruta local.
    # Si el cliente ya mandó 'url', asumimos que es un enlace directo a su PC.
    if action.get("type") == "file_transfer" and action.get("local_path") and not action.get("url"):
        print("[INFO POST] Fallback: Generando URL desde el servidor (esto no debería pasar en el flujo normal).")
        real_path = action["local_path"]
        if NGROK_URL:
            encoded_path = urllib.parse.quote(real_path)
            action["url"] = f"{NGROK_URL}/blitzo_file_download?path={encoded_path}"
        else:
            # Fallback si no hay Ngrok (solo funcionará en la misma red WiFi)
            encoded_path = urllib.parse.quote(real_path)
            action["url"] = f"http://{request.host}/blitzo_file_download?path={encoded_path}"

    cola[perfil].append(action)
    print(f"[{perfil}] 📥 Acción encolada para '{target}'. URL: {action.get('url')}")
    print(f"    -> Buzón Móvil actual: {PENDING_MOBILE_ACTIONS}")
    print(f"    -> Buzón PC actual: {PENDING_PC_ACTIONS}")
    return jsonify({"status": "ok"})

@app.route('/blitzo_debug', methods=['POST'])
def blitzo_debug():
    """ Ruta temporal para depuración remota desde el móvil """
    data = request.json
    msg = data.get("msg", "Sin mensaje")
    print(f"MOBILE: {msg[:50]}...")
    return jsonify({"status": "ok"}), 200

@app.route('/blitzo_command', methods=['POST'])
def procesar_orden():
    # --- 1. RECEPCIÓN DE SUMINISTROS (TEXTO Y ARCHIVOS) ---
    orden_usuario = request.form.get("orden", "").strip()
    perfil_usuario = request.form.get("perfil", "comandante")
    archivo = request.files.get("archivo")
    
    contenidos_para_gemini = []
    nombre_archivo_temp = None
    
    # --- 2. SELECCIÓN TÁCTICA DEL MODELO ---
    # Usamos Pro para archivos o para peticiones complejas de código
    keywords_pro = ["escribe un código", "programa en", "archivo .ino", "arduino", "python", "script", "modifica el código", "busca el archivo", "analiza este archivo"]
    if archivo or any(keyword in orden_usuario.lower() for keyword in keywords_pro):
        modelo_a_usar = model_code
        print("IA CÓDIGO (3-Flash): Analizando petición compleja...")
    else:
        modelo_a_usar = model_chat
        print("IA CHAT (3.1-Lite): Respuesta rápida...")

    # --- 3. LOGÍSTICA DE ARCHIVOS (GOOGLE FILE API) ---
    if archivo:
        nombre_archivo_temp = f"./temp_{archivo.filename}"
        archivo.save(nombre_archivo_temp)
        
        try:
            archivo_google = genai.upload_file(path=nombre_archivo_temp, display_name=archivo.filename)
            
            # Esperar procesamiento de visión
            while archivo_google.state.name == "PROCESSING":
                time.sleep(1)
                archivo_google = genai.get_file(archivo_google.name)
            
            contenidos_para_gemini.append(archivo_google)
            print("ARCHIVO: Analizado OK")
        except Exception as e:
            print("ERROR: File API")

    # --- 4. SINCRONIZACIÓN DE CONTEXTO ---
    eventos_actuales = cargar_calendario_fisico(perfil_usuario)
    contexto_calendario = "\n=== CRONOGRAMA DE MISIONES BILW ===\n"
    if eventos_actuales:
        for ev in eventos_actuales:
            contexto_calendario += f"- OBJETIVO: {ev.get('mision')} | FECHA: {ev.get('dia')}/{ev.get('mes')} | HORA: {ev.get('hora')}\n"
    else:
        contexto_calendario += "El cronograma está vacío. Sin objetivos pendientes.\n"

    # --- 4.1. INTELIGENCIA DE NOTAS (CONTEXTO) ---
    _, ruta_notas = obtener_rutas_perfil(perfil_usuario)
    contexto_notas = "\n=== NOTAS DE INTELIGENCIA (KEEP) ===\n"
    if os.path.exists(ruta_notas):
        try:
            with open(ruta_notas, "r", encoding="utf-8") as f:
                notas_data = json.load(f)
                if notas_data:
                    for n in notas_data:
                        contexto_notas += f"- [{n.get('fecha')}] {n.get('contenido')}\n"
                else: contexto_notas += "Sin notas registradas.\n"
        except: contexto_notas += "Error de lectura en notas.\n"
    else:
        contexto_notas += "Sin notas registradas.\n"

    # --- 4.2. NÚCLEO DE PERSONALIDAD EVOLUTIVA ---
    personalidad = cargar_personalidad(perfil_usuario)
    contexto_personalidad = f"\n=== NÚCLEO DE PERSONALIDAD (PSIQUE IA) ===\n{json.dumps(personalidad, ensure_ascii=False)}\n"

    memoria_pasada = cargar_memoria(perfil_usuario)
    
    # Prompt con esteroides (añadimos instrucción de precisión para archivos)
    instruccion_vision = ""
    if archivo:
        instruccion_vision = "ESTÁS EN MODO ANÁLISIS PRO: Cruza NITs con fechas con precisión del 100%. No inventes datos."

    # Selección de personalidad según perfil
    prompt_base = PROMPTS_PERFIL.get(perfil_usuario, PROMPTS_PERFIL["comandante"])

    prompt_final = (
        f"{prompt_base}\n"
        f"{INSTRUCCIONES_SISTEMA}\n\n"
        f"PERFIL ACTIVO: [{perfil_usuario}]\n"
        f"{instruccion_vision}\n"
        f"INFORMACIÓN TÁCTICA LOCAL (CALENDARIO):\n{contexto_calendario}\n"
        f"ESTADO DE RELACIÓN Y PERSONALIDAD:\n{contexto_personalidad}\n"
        f"{contexto_notas}\n"
        f"MEMORIA RECIENTE DE CONVERSACIÓN:\n{memoria_pasada}\n\n"
        f"ORDEN DEL COMANDANTE: {orden_usuario}"
    )
    
    contenidos_para_gemini.append(prompt_final)

    try:
        # --- 5. GENERACIÓN DE RESPUESTA MULTIMODAL ---
        # Usamos el modelo seleccionado en el paso 2
        response = modelo_a_usar.generate_content(contenidos_para_gemini)
        res_cruda = response.text
        accion_fisica = None 

        # --- 6. DETECCIÓN DE MÚSICA ---
        match_musica = re.search(r"\[MUSICA\]\s*(.*?)\s*/\s*\[artista\]\s*(.*?)\s*/", res_cruda, re.IGNORECASE)
        if match_musica:
            cancion = match_musica.group(1).strip()
            artista = match_musica.group(2).strip()
            try:
                resultados = ytmusic.search(f"{cancion} {artista}", filter="songs")
                video_id = resultados[0]['videoId'] if resultados else None
                url_final = f"https://music.youtube.com/watch?v={video_id}&autoplay=1" if video_id else f"https://music.youtube.com/search?q={cancion}+{artista}"
                accion_fisica = {"tipo": "open_url", "url": url_final}
            except:
                accion_fisica = {"tipo": "open_url", "url": f"https://music.youtube.com/search?q={cancion}+{artista}"}

        # --- 7. DETECCIÓN MULTI-EVENTO (CALENDARIO) ---
        pattern_cal = r"\[CALENDARIO\]\s*(.*?)\s*/\s*\[FECHA\]\s*(.*?)\s*/\s*\[HORA\]\s*(.*?)\s*/"
        matches_cal = list(re.finditer(pattern_cal, res_cruda, re.IGNORECASE))
        
        eventos_nuevos = []
        if matches_cal:
            eventos_calendario = cargar_calendario_fisico(perfil_usuario) 
            for m in matches_cal:
                try:
                    mision_ia = m.group(1).strip()
                    fecha_ia = m.group(2).strip()
                    hora_ia = m.group(3).strip()
                    
                    dia_ia, mes_ia = fecha_ia.split('/')
                    evento = {
                        "mision": mision_ia, "fecha": fecha_ia, "hora": hora_ia,
                        "dia": int(dia_ia), "mes": int(mes_ia)
                    }
                    eventos_calendario.append(evento)
                    eventos_nuevos.append(evento)
                except Exception as e:
                    print("ERROR: Evento calendario")

            guardar_calendario_fisico(eventos_calendario, perfil_usuario)
            accion_fisica = {"tipo": "ia_calendar_multi", "cantidad": len(eventos_nuevos), "data": eventos_nuevos}

        # --- 9. DETECCIÓN DE CÓDIGO (ARDUINO / CURSOR) ---
        # A) Arduino
        # Formato: ||ARDUINO:MODO:FILENAME.ino|| ...código... ||END_ARDUINO||
        for match_arduino in re.finditer(r"\|\|ARDUINO(?::(UPLOAD|OPEN|CREATE))?(?::(.*?))?\|\|(.*?)\|\|END_ARDUINO\|\|", res_cruda, re.DOTALL):
            mode = match_arduino.group(1)      # Puede ser UPLOAD, OPEN, CREATE o None
            filename = match_arduino.group(2)  # Puede ser el nombre del archivo o None
            code = match_arduino.group(3).strip()
            
            # LIMPIEZA ROBUSTA: Eliminar ```cpp ... ``` si la IA lo añade por error.
            markdown_match = re.search(r"```(?:cpp|c\+\+|arduino)?\s*\n(.*?)\n?```", code, re.DOTALL)
            if markdown_match:
                code = markdown_match.group(1).strip()

            if not mode: mode = "OPEN" # Por seguridad, abrir por defecto si no hay etiqueta
            
            if perfil_usuario not in PENDING_PC_ACTIONS: PENDING_PC_ACTIONS[perfil_usuario] = []
            PENDING_PC_ACTIONS[perfil_usuario].append({"type": "arduino", "code": code, "mode": mode.lower(), "filename": filename})
            # Ocultar el código crudo de la respuesta de voz/texto para no saturar
            res_cruda = res_cruda.replace(match_arduino.group(0), f" [Procesando Arduino ({mode})...] ")

        # B) Cursor / Archivos
        # También usamos finditer para permitir crear múltiples archivos en Cursor
        for match_cursor in re.finditer(r"\|\|CURSOR:(.*?)\|\|(.*?)\|\|END_CURSOR\|\|", res_cruda, re.DOTALL):
            filename = match_cursor.group(1).strip()
            content = match_cursor.group(2).strip()

            # LIMPIEZA ROBUSTA: Eliminar ```python ... ``` si la IA lo añade por error.
            markdown_match = re.search(r"```(?:python|py|txt|text|javascript|js|html|css)?\s*\n(.*?)\n?```", content, re.DOTALL)
            if markdown_match:
                content = markdown_match.group(1).strip()

            if perfil_usuario not in PENDING_PC_ACTIONS: PENDING_PC_ACTIONS[perfil_usuario] = []
            PENDING_PC_ACTIONS[perfil_usuario].append({"type": "cursor", "filename": filename, "content": content})
            res_cruda = res_cruda.replace(match_cursor.group(0), f" [Archivo {filename}...] ")

        # C) Aprendizaje en tiempo real (LEARN)
        for match_learn in re.finditer(r"\|\|LEARN:(.*?)\|\|", res_cruda, re.DOTALL):
            nueva_info = match_learn.group(1).strip()
            p = cargar_personalidad(perfil_usuario)
            if "perfil_juan" not in p: p["perfil_juan"] = {"datos_biograficos": [], "preferencias": [], "proyectos": [], "circulo_social": []}
            
            # Clasificación simple por palabras clave
            if any(w in nueva_info.lower() for w in ["gusta", "ama", "odia", "prefiere"]): p["perfil_juan"]["preferencias"].append(nueva_info)
            elif any(w in nueva_info.lower() for w in ["amigo", "amiga", "mama", "papa", "novia"]): p["perfil_juan"]["circulo_social"].append(nueva_info)
            elif any(w in nueva_info.lower() for w in ["proyecto", "clase", "tarea", "trabajo"]): p["perfil_juan"]["proyectos"].append(nueva_info)
            else: p["perfil_juan"]["datos_biograficos"].append(nueva_info)
            
            # Persistir inmediatamente
            with open(obtener_ruta_personalidad(perfil_usuario), "w", encoding="utf-8") as f:
                json.dump(p, f, indent=4, ensure_ascii=False)
            res_cruda = res_cruda.replace(match_learn.group(0), "") # Ocultar de la respuesta final

        # --- 10. DETECCIÓN DE ENVÍO DE ARCHIVOS (SEND_FILE) ---
        match_file = re.search(r"\|\|SEND_FILE:(.*?)\|\|", res_cruda)
        if match_file:
            path_hint = match_file.group(1).strip()
            
            # LÓGICA DELEGADA: Siempre se pide al PC Cliente que busque el archivo, pero ignoramos placeholders
            if "ruta_deducida" not in path_hint and len(path_hint) > 3:
                print(f"[NUCLEO] Orden de búsqueda de archivo recibida. Delegando a PC: {path_hint}")
                if perfil_usuario not in PENDING_PC_ACTIONS: PENDING_PC_ACTIONS[perfil_usuario] = []
                PENDING_PC_ACTIONS[perfil_usuario].append({"type": "search_file", "query": path_hint})
                
                # Limpiar la etiqueta de la respuesta y añadir un mensaje de feedback.
                res_cruda = res_cruda.replace(match_file.group(0), "")
                res_cruda += f"\n[SISTEMA] Solicitando archivo '{os.path.basename(path_hint)}' al PC Centinela. Espere enlace..."

        # --- 8. PERSISTENCIA Y LIMPIEZA ---
        res_limpia = purificar_respuesta_blitzo(res_cruda)
        guardar_en_memoria(orden_usuario, res_limpia, perfil_usuario)

        if nombre_archivo_temp and os.path.exists(nombre_archivo_temp):
            os.remove(nombre_archivo_temp)

        return jsonify({
            "status": "success",
            "respuesta": res_limpia,
            "accion": accion_fisica,
            "emisor": "Blitzo Zero"
        })

    except Exception as e:
        print("ERROR CRITICO")
        error_trace = traceback.format_exc()
        print(error_trace)
        return jsonify({"status": "error", "mensaje": f"Fallo Crítico del Núcleo:\n{error_trace}"}), 500

@app.route('/blitzo_personality/distill', methods=['POST'])
def destilar_personalidad():
    """ Proceso de Destilación de Memoria: Analiza la sesión y evoluciona el JSON """
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    nueva_interaccion = datos.get("texto_sesion", "")
    
    if not nueva_interaccion:
        return jsonify({"status": "no_data"}), 200

    personalidad_actual = cargar_personalidad(perfil)
    
    prompt_destilador = (
        f"Eres el Sistema de Memoria de Blitzo.\n"
        f"Tu misión es extraer CUALQUIER dato nuevo sobre Juan de la última conversación.\n"
        f"PERFIL ACTUAL: {json.dumps(personalidad_actual)}\n"
        f"ÚLTIMA INTERACCIÓN: {nueva_interaccion}\n\n"
        f"INSTRUCCIONES:\n"
        f"1. Actualiza 'perfil_juan' con gustos, proyectos, personas o hechos mencionados.\n"
        f"2. Ajusta 'nivel_confianza' (escala 0.0 a 100.0) según la calidez de Juan.\n"
        f"3. En 'estilo_ia_evolucionado', describe brevemente cómo debería Blitzo actuar ahora (ej: 'Más bromista', 'Serio y eficiente', 'Curioso').\n"
        f"RESPONDE ÚNICAMENTE CON EL JSON ACTUALIZADO."
    )

    try:
        response = model_code.generate_content(prompt_destilador)
        # Limpiar posible markdown del JSON
        res_text = re.sub(r'```json\s*|\s*```', '', response.text).strip()
        nueva_personalidad = json.loads(res_text)
        
        # Persistir
        ruta = obtener_ruta_personalidad(perfil)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(nueva_personalidad, f, indent=4, ensure_ascii=False)
            
        print(f"[EVOLUCIÓN] Personalidad de '{perfil}' actualizada.")
        return jsonify({"status": "success", "personalidad": nueva_personalidad})
    except Exception as e:
        print(f"[ERROR DESTILACIÓN]: {e}")
        return jsonify({"status": "error", "mensaje": str(e)}), 500

@app.route('/blitzo_personality', methods=['GET'])
def get_personality():
    perfil = request.args.get("perfil", "comandante")
    return jsonify(cargar_personalidad(perfil))

@app.route('/blitzo_keep', methods=['GET', 'POST'])
def gestionar_notas():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        if guardar_nota_local(datos.get("contenido"), perfil):
            return jsonify({"status": "success", "mensaje": "Nota guardada."})
        return jsonify({"status": "error"}), 500
    
    perfil = request.args.get("perfil", "comandante")
    _, ruta_notas = obtener_rutas_perfil(perfil)
    
    if os.path.exists(ruta_notas):
        with open(ruta_notas, "r", encoding="utf-8") as f:
            return jsonify(json.load(f))
    return jsonify([])

@app.route('/delete_note', methods=['POST'])
def delete_note():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    id_nota = datos.get("id")
    
    _, ruta_notas = obtener_rutas_perfil(perfil)
    if os.path.exists(ruta_notas):
        with open(ruta_notas, "r", encoding="utf-8") as f:
            notas = json.load(f)
        
        notas = [n for n in notas if str(n.get("id")) != str(id_nota)]
        
        with open(ruta_notas, "w", encoding="utf-8") as f:
            json.dump(notas, f, indent=4, ensure_ascii=False)
            
        return jsonify({"status": "ok"}), 200
    return jsonify({"status": "error"}), 404

@app.route('/blitzo_characters', methods=['GET', 'POST'])
def gestionar_personajes():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        nombre = datos.get("nombre", "").strip()
        descripcion = datos.get("descripcion", "").strip()
        
        ruta = obtener_ruta_personajes(perfil)
        personajes = []
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as f:
                personajes = json.load(f)
        
        nuevo_pj = {"id": len(personajes) + 1, "nombre": nombre, "descripcion": descripcion}
        personajes.append(nuevo_pj)
        
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(personajes, f, indent=4, ensure_ascii=False)
            
        return jsonify({"status": "ok", "mensaje": "Personaje reclutado."})
    
    perfil = request.args.get("perfil", "comandante")
    ruta = obtener_ruta_personajes(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f: return jsonify(json.load(f))
    return jsonify([])

@app.route('/blitzo_characters/delete', methods=['POST'])
def delete_character():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    char_id = datos.get("id")
    ruta = obtener_ruta_personajes(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            chars = json.load(f)
        chars = [c for c in chars if str(c.get("id")) != str(char_id)]
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(chars, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok"})
    return jsonify({"status": "error"}), 404

@app.route('/blitzo_stories', methods=['GET', 'POST'])
def gestionar_historias():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        nombre = datos.get("nombre", "").strip()
        personajes = datos.get("personajes", [])
        contexto_id = datos.get("contexto_id") # ID de historia base para contexto
        
        ruta = obtener_ruta_historias(perfil)
        historias = []
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as f:
                historias = json.load(f)
        
        nueva_historia = {
            "id": len(historias) + 1,
            "nombre": nombre,
            "personajes": personajes,
            "contexto_id": contexto_id,
            "fecha_creacion": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "chat": []
        }
        historias.append(nueva_historia)
        
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(historias, f, indent=4, ensure_ascii=False)
            
        return jsonify({"status": "ok", "mensaje": "Historia creada.", "id": nueva_historia["id"]})
    
    perfil = request.args.get("perfil", "comandante")
    ruta = obtener_ruta_historias(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f: return jsonify(json.load(f))
    return jsonify([])

@app.route('/blitzo_stories/chat', methods=['POST'])
def chat_historia():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    historia_id = datos.get("id")
    mensaje_usuario = datos.get("mensaje")
    
    ruta_historias = obtener_ruta_historias(perfil)
    ruta_personajes = obtener_ruta_personajes(perfil)
    
    # 1. Cargar datos
    historias = []
    if os.path.exists(ruta_historias):
        with open(ruta_historias, "r", encoding="utf-8") as f: historias = json.load(f)
    
    historia_actual = next((h for h in historias if h["id"] == historia_id), None)
    if not historia_actual: return jsonify({"status": "error", "mensaje": "Historia no encontrada"}), 404

    personajes_data = []
    if os.path.exists(ruta_personajes):
        with open(ruta_personajes, "r", encoding="utf-8") as f: personajes_data = json.load(f)

    # 2. Construir Contexto de Personajes
    nombres_pjs = historia_actual.get("personajes", [])
    detalles_pjs = [p for p in personajes_data if p["nombre"] in nombres_pjs]
    texto_personajes = "\n".join([f"- {p['nombre']}: {p['descripcion']}" for p in detalles_pjs])

    # 3. Construir Contexto de Historia Previa (Si existe)
    texto_contexto_previo = ""
    if historia_actual.get("contexto_id"):
        h_prev = next((h for h in historias if h["id"] == historia_actual["contexto_id"]), None)
        if h_prev:
            # Tomamos los últimos 6 intercambios de la historia anterior como referencia
            chat_prev = h_prev.get("chat", [])[-6:]
            texto_contexto_previo = "CONTEXTO DE LA AVENTURA ANTERIOR:\n" + "\n".join([f"{m['rol'].upper()}: {m['texto']}" for m in chat_prev])

    # 4. Historial Actual
    historial_chat = historia_actual.get("chat", [])
    texto_historial = "\n".join([f"{m['rol'].upper()}: {m['texto']}" for m in historial_chat])

    # 5. Prompt de Ingeniería Narrativa
    prompt = (
        f"Actúa como un Escritor de Novelas Experto. Tu objetivo es narrar una historia inmersiva.\n"
        f"PERSONAJES EN ESCENA:\n{texto_personajes}\n\n"
        f"{texto_contexto_previo}\n\n"
        f"HISTORIA PREVIA (Contexto):\n{texto_historial}\n\n"
        f"INSTRUCCIÓN DEL DIRECTOR (USUARIO): {mensaje_usuario}\n\n"
        f"TAREA: Genera la continuación de la escena basándote en la instrucción. "
        f"Escribe estrictamente en formato de NOVELA (prosa literaria). "
        f"NO uses formato de guion teatral (ej: 'Personaje: Hola'). Integra los diálogos fluidamente en la narración. "
        f"Describe profundamente el entorno, las emociones internas y las acciones físicas. Sé creativo y detallista."
    )

    try:
        # Usamos el modelo Pro para mejor narrativa
        response = model_code.generate_content(prompt)
        respuesta_ia = response.text
        
        # Guardar en el historial
        historia_actual["chat"].append({"rol": "director", "texto": mensaje_usuario, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        historia_actual["chat"].append({"rol": "narrador", "texto": respuesta_ia, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})
        
        with open(ruta_historias, "w", encoding="utf-8") as f:
            json.dump(historias, f, indent=4, ensure_ascii=False)
            
        return jsonify({"status": "ok", "respuesta": respuesta_ia})
    except Exception as e:
        print("ERROR: Historia")
        return jsonify({"status": "error", "mensaje": str(e)}), 500

@app.route('/blitzo_stories/update', methods=['POST'])
def update_story():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    historia_id = datos.get("id")
    nuevos_personajes = datos.get("nuevos_personajes", [])
    nuevo_contexto = datos.get("contexto_id")

    ruta = obtener_ruta_historias(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            historias = json.load(f)
        
        for h in historias:
            if h["id"] == historia_id:
                # Agregar personajes sin duplicar
                current_chars = set(h.get("personajes", []))
                for char in nuevos_personajes:
                    current_chars.add(char)
                h["personajes"] = list(current_chars)
                
                if nuevo_contexto is not None:
                    h["contexto_id"] = nuevo_contexto
                
                with open(ruta, "w", encoding="utf-8") as f:
                    json.dump(historias, f, indent=4, ensure_ascii=False)
                return jsonify({"status": "ok", "mensaje": "Historia actualizada"})
    
    return jsonify({"status": "error", "mensaje": "Historia no encontrada"}), 404

@app.route('/blitzo_stories/delete', methods=['POST'])
def delete_story():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    story_id = datos.get("id")
    ruta = obtener_ruta_historias(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            stories = json.load(f)
        stories = [s for s in stories if str(s.get("id")) != str(story_id)]
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(stories, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok"})
    return jsonify({"status": "error"}), 404

# --- GESTIÓN DE PLAYLISTS MUSICALES ---
@app.route('/blitzo_music/playlists', methods=['GET', 'POST'])
def gestionar_playlists_musicales():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        playlists = datos.get("playlists", {})
        
        ruta = obtener_ruta_playlists_musicales(perfil)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(playlists, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok", "mensaje": "Playlists guardadas en el núcleo"})
    
    # GET
    perfil = request.args.get("perfil", "comandante")
    ruta = obtener_ruta_playlists_musicales(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            try:
                return jsonify(json.load(f))
            except: return jsonify({})
    return jsonify({})


    return jsonify({"status": "error"}), 404

# --- GESTIÓN DE LISTAS (CHECKLISTS) ---
@app.route('/blitzo_lists', methods=['GET', 'POST'])
def gestionar_listas():
    perfil = request.args.get("perfil", "comandante") if request.method == 'GET' else request.json.get("perfil", "comandante")
    ruta = obtener_ruta_listas(perfil)
    
    listas = []
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            try:
                listas = json.load(f)
            except: pass

    if request.method == 'POST':
        datos = request.json
        titulo = datos.get("titulo", "Nueva Lista")
        items_raw = datos.get("items", []) # Lista de textos
        nuevo_id_lista = int(time.time() * 1000)
        items_procesados = []
        
        for i, txt in enumerate(items_raw):
            if txt.strip():
                items_procesados.append({
                    "id": f"{nuevo_id_lista}_{i}", # ID único para el item
                    "texto": txt.strip(),
                    "completado": False
                })
        
        if titulo and items_procesados:
            nueva_lista = {
                "id": nuevo_id_lista,
                "titulo": titulo,
                "items": items_procesados,
                "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
            listas.append(nueva_lista)
            
            with open(ruta, "w", encoding="utf-8") as f:
                json.dump(listas, f, indent=4, ensure_ascii=False)
                
            return jsonify({"status": "ok", "mensaje": "Lista creada."})
        return jsonify({"status": "error", "mensaje": "Datos incompletos."}), 400
    
    return jsonify(listas)

@app.route('/blitzo_lists/actions', methods=['POST'])
def acciones_listas():
    """ Endpoint unificado para manipular listas e items """
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    accion = datos.get("accion")
    list_id = datos.get("list_id")
    
    ruta = obtener_ruta_listas(perfil)
    if not os.path.exists(ruta): return jsonify({"status": "error"}), 404
    
    with open(ruta, "r", encoding="utf-8") as f:
        listas = json.load(f)
    
    found = False
    for i, l in enumerate(listas):
        if str(l["id"]) == str(list_id):
            if accion == 'delete_list':
                del listas[i]
                found = True
                break
            
            elif accion == 'add_item':
                texto = datos.get("texto", "").strip()
                if texto:
                    # Usar un ID más robusto para el item
                    nuevo_id_item = f"{list_id}_{int(time.time() * 1000)}"
                    l.setdefault("items", []).append({
                        "id": nuevo_id_item,
                        "texto": texto,
                        "completado": False
                    })
                    found = True
            
            else: # Acciones sobre items existentes
                item_id = datos.get("item_id")
                for j, item in enumerate(l.get("items", [])):
                    if str(item["id"]) == str(item_id):
                        if accion == 'toggle':
                            item["completado"] = not item["completado"]
                        elif accion == 'delete_item':
                            del l["items"][j]
                        found = True
                        break
            break
            
    if found:
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(listas, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok"})
    return jsonify({"status": "error"}), 404

# --- GESTIÓN DE HÁBITOS ---
@app.route('/blitzo_habits', methods=['GET', 'POST'])
def gestionar_habitos():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        nombre = datos.get("nombre", "").strip()
        dias = datos.get("dias", []) # Lista de ints 0-6 (Lunes-Domingo)
        items_dias = datos.get("items_dias", {}) # Dict {dia_idx: texto}
        habito_id = datos.get("id") # Si viene ID, es edición
        
        ruta = obtener_ruta_habitos(perfil)
        habitos = []
        if os.path.exists(ruta):
            with open(ruta, "r", encoding="utf-8") as f:
                habitos = json.load(f)
        
        if habito_id:
            # EDICIÓN
            for h in habitos:
                if str(h["id"]) == str(habito_id):
                    h["nombre"] = nombre
                    h["dias"] = dias
                    h["items_dias"] = items_dias
                    break
        else:
            # CREACIÓN
            nuevo_habito = {
                "id": int(time.time() * 1000),
                "nombre": nombre,
                "dias": dias,
                "items_dias": items_dias,
                "checks": [] # Lista de fechas "YYYY-MM-DD" completadas
            }
            habitos.append(nuevo_habito)
        
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(habitos, f, indent=4, ensure_ascii=False)
            
        return jsonify({"status": "ok", "mensaje": "Hábito creado."})
    
    perfil = request.args.get("perfil", "comandante")
    ruta = obtener_ruta_habitos(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f: return jsonify(json.load(f))
    return jsonify([])

@app.route('/blitzo_habits/check', methods=['POST'])
def check_habito():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    habito_id = datos.get("id")
    fecha = datos.get("fecha") # YYYY-MM-DD
    
    ruta = obtener_ruta_habitos(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            habitos = json.load(f)
        
        for h in habitos:
            if str(h["id"]) == str(habito_id):
                if fecha in h["checks"]:
                    h["checks"].remove(fecha) # Desmarcar
                else:
                    h["checks"].append(fecha) # Marcar
                break
        
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(habitos, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok"})
    return jsonify({"status": "error"}), 404

@app.route('/blitzo_habits/delete', methods=['POST'])
def delete_habito():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    habito_id = datos.get("id")
    
    ruta = obtener_ruta_habitos(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            habitos = json.load(f)
        
        habitos = [h for h in habitos if str(h["id"]) != str(habito_id)]
        
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(habitos, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok"})
    return jsonify({"status": "error"}), 404

# --- GESTIÓN DE MÚSICA EN LA NUBE ---
@app.route('/blitzo_music/upload', methods=['POST'])
def upload_music():
    perfil = request.form.get("perfil", "comandante")
    ruta_dir = obtener_ruta_musica(perfil)
    
    # Guardar archivo de audio/video principal
    archivo_principal = request.files.get("file")
    if not archivo_principal or not archivo_principal.filename:
        return jsonify({"status": "error", "mensaje": "No se proporcionó archivo principal."}), 400
    
    ruta_principal = os.path.join(ruta_dir, archivo_principal.filename)
    archivo_principal.save(ruta_principal)

    # Guardar archivo de carátula (opcional), renombrándolo para que coincida
    archivo_cover = request.files.get("cover")
    if archivo_cover and archivo_cover.filename:
        base_name, _ = os.path.splitext(archivo_principal.filename)
        _, cover_ext = os.path.splitext(archivo_cover.filename)
        cover_filename = f"{base_name}{cover_ext}"
        ruta_cover = os.path.join(ruta_dir, cover_filename)
        archivo_cover.save(ruta_cover)

    # Guardar archivo de video (opcional)
    archivo_video = request.files.get("video")
    if archivo_video and archivo_video.filename:
        ruta_video = os.path.join(ruta_dir, archivo_video.filename)
        archivo_video.save(ruta_video)

    return jsonify({
        "status": "ok",
        "mensaje": "Archivo recibido y almacenado en su formato original, sin traducciones ni conversiones.",
        "filename": archivo_principal.filename
    })

@app.route('/blitzo_music/list', methods=['GET'])
def list_music():
    perfil = request.args.get("perfil", "comandante")
    ruta_dir = obtener_ruta_musica(perfil)
    # Listamos audio E IMÁGENES para que el cliente pueda sincronizar carátulas
    archivos = [f for f in os.listdir(ruta_dir) if f.lower().endswith(('.mp3', '.wav', '.ogg', '.m4a', '.jpg', '.png', '.jpeg', '.mp4'))]
    return jsonify(archivos)

@app.route('/blitzo_music/download', methods=['GET'])
def download_music():
    perfil = request.args.get("perfil", "comandante")
    filename = request.args.get("filename")
    ruta_dir = obtener_ruta_musica(perfil)
    ruta_archivo = os.path.join(ruta_dir, filename)
    if os.path.exists(ruta_archivo):
        return send_file(ruta_archivo)
    return jsonify({"status": "error"}), 404

@app.route('/blitzo_music/delete', methods=['POST'])
def delete_music():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    filename = datos.get("filename")
    if not filename:
        return jsonify({"status": "error", "mensaje": "Falta el nombre del archivo"}), 400
    
    ruta_dir = obtener_ruta_musica(perfil)
    ruta_archivo = os.path.join(ruta_dir, filename)
    
    if os.path.exists(ruta_archivo):
        try:
            os.remove(ruta_archivo)
            base, _ = os.path.splitext(ruta_archivo)
            if os.path.exists(base + ".jpg"): os.remove(base + ".jpg")
            if os.path.exists(base + ".png"): os.remove(base + ".png")
            if os.path.exists(base + ".mp4"): os.remove(base + ".mp4")
            print(f"MUSICA: {filename} eliminado")
            return jsonify({"status": "ok"})
        except Exception as e:
            return jsonify({"status": "error", "mensaje": str(e)}), 500
    return jsonify({"status": "not_found"}), 404

# --- GESTIÓN DE DRIVE (EXTRAS) ---
@app.route('/blitzo_drive/slots', methods=['GET', 'POST'])
def gestionar_drive_slots():
    if request.method == 'POST':
        datos = request.json
        perfil = datos.get("perfil", "comandante")
        slots = datos.get("slots", [])
        
        ruta = obtener_ruta_drive_slots(perfil)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(slots, f, indent=4, ensure_ascii=False)
        return jsonify({"status": "ok", "mensaje": "Slots guardados"})
    
    perfil = request.args.get("perfil", "comandante")
    ruta = obtener_ruta_drive_slots(perfil)
    if os.path.exists(ruta):
        with open(ruta, "r", encoding="utf-8") as f:
            return jsonify(json.load(f))
    return jsonify([""] * 5) # Default 5 empty slots

@app.route('/blitzo_drive/file', methods=['GET', 'POST'])
def gestionar_drive_file():
    if request.method == 'POST':
        perfil = request.form.get("perfil", "comandante")
        archivo = request.files.get("file")
        if archivo:
            ruta_dir = obtener_ruta_drive_file(perfil)
            # Limpiar archivos anteriores (Solo 1 permitido)
            for f in os.listdir(ruta_dir):
                try: os.remove(os.path.join(ruta_dir, f))
                except: pass
            
            archivo.save(os.path.join(ruta_dir, archivo.filename))
            return jsonify({"status": "ok", "filename": archivo.filename})
        return jsonify({"status": "error", "mensaje": "No file"}), 400
    
    # GET para listar
    perfil = request.args.get("perfil", "comandante")
    ruta_dir = obtener_ruta_drive_file(perfil)
    files = os.listdir(ruta_dir) if os.path.exists(ruta_dir) else []
    if files:
        return jsonify({"status": "ok", "filename": files[0]})
    return jsonify({"status": "empty"})

@app.route('/blitzo_drive/download', methods=['GET'])
def download_drive_file():
    perfil = request.args.get("perfil", "comandante")
    ruta_dir = obtener_ruta_drive_file(perfil)
    files = os.listdir(ruta_dir) if os.path.exists(ruta_dir) else []
    if files:
        return send_file(os.path.join(ruta_dir, files[0]), as_attachment=True)
    return jsonify({"status": "error", "mensaje": "No file"}), 404

@app.route('/blitzo_drive/delete_file', methods=['POST'])
def delete_drive_file():
    datos = request.json
    perfil = datos.get("perfil", "comandante")
    ruta_dir = obtener_ruta_drive_file(perfil)
    
    if os.path.exists(ruta_dir):
        for f in os.listdir(ruta_dir):
            try: os.remove(os.path.join(ruta_dir, f))
            except: pass
            
    return jsonify({"status": "ok"})

# --- Archivos para el instalador (cliente, recursos) ---
BLITZO_FILES_ALLOWED = {
    "blitzo_cliente.py", "blitzo_core.py", "fondo.jpg", "blitzo3.png", "logo.png", "logo.ico",
    "blitzo_config.json", "blitzo_profile.json", "requirements.txt"
}

@app.route('/blitzo_files/download', methods=['GET'])
def download_blitzo_file():
    """Sirve archivos del proyecto para el instalador: cliente, fondo, blitzo3, logo."""
    filename = request.args.get("filename")
    if not filename or filename not in BLITZO_FILES_ALLOWED:
        return jsonify({"status": "error", "mensaje": "Archivo no permitido"}), 400
    ruta_archivo = resource_path(filename)
    if os.path.exists(ruta_archivo):
        return send_file(ruta_archivo, as_attachment=True, download_name=filename)
    return jsonify({"status": "error", "mensaje": "Archivo no encontrado"}), 404

@app.route('/get_background/<path:filename>')
def get_background(filename):
    """Sirve las imágenes de fondo para los temas."""
    # Por seguridad, no permitir rutas que suban de directorio
    if '..' in filename or filename.startswith('/'):
        return "Acceso no permitido", 403
    
    # 1. Buscar en la carpeta de fondos (temas personalizados)
    ruta_fondos = os.path.join(BACKGROUNDS_DIR, filename)
    if os.path.exists(ruta_fondos):
        return send_file(ruta_fondos)
        
    # 2. Buscar en la raíz (para fondo.jpg por defecto)
    ruta_raiz = resource_path(filename)
    if os.path.exists(ruta_raiz):
        return send_file(ruta_raiz)

    return "Archivo no encontrado", 404

@app.route('/get_avatar/<path:filename>')
def get_avatar(filename):
    """Sirve las imágenes de avatar para los temas."""
    # Por seguridad, no permitir rutas que suban de directorio
    if '..' in filename or filename.startswith('/'):
        return "Acceso no permitido", 403
    
    # 1. Buscar en la carpeta de avatares
    ruta_avatar = os.path.join(AVATARS_DIR, filename)
    if os.path.exists(ruta_avatar):
        return send_file(ruta_avatar)
        
    # 2. Buscar en la raíz (para blitzo3.png por defecto)
    ruta_raiz = resource_path(filename)
    if os.path.exists(ruta_raiz):
        return send_file(ruta_raiz)

    return "Archivo no encontrado", 404

@app.route('/blitzo_file_download', methods=['GET'])
def download_arbitrary_file():
    file_path = request.args.get('path')
    if file_path and os.path.exists(file_path) and os.path.isfile(file_path):
        return send_file(file_path, as_attachment=True)
    return "Archivo no encontrado", 404

@app.route('/resolve_path', methods=['POST'])
def resolve_path_api():
    """ Endpoint local para que el cliente resuelva rutas usando el PC """
    return jsonify({"status": "error", "mensaje": "Este endpoint está obsoleto. La resolución de rutas ahora es manejada por el cliente."}), 410

@app.route('/get_history', methods=['GET'])
def get_history():
    try:
        perfil = request.args.get("perfil", "comandante")
        historial = obtener_historial_estructurado(perfil)
        return jsonify({
            "status": "success",
            "historial": historial
        })
    except Exception as e:
        return jsonify({"status": "error", "mensaje": str(e)}), 500

@app.route('/get_voice', methods=['POST'])
def obtener_voz():
    datos = request.json
    texto = datos.get("texto")
    
    # Sistema de Caché de Audio (Para respuestas rápidas como "A la orden")
    filename = hashlib.md5(texto.encode('utf-8')).hexdigest() + ".mp3"
    filepath = os.path.join(AUDIO_CACHE_DIR, filename)
    
    if os.path.exists(filepath):
        return send_file(filepath, mimetype="audio/mpeg")

    # Si no existe, generamos y guardamos
    audio_bytes = asyncio.run(generar_audio_servidor(texto))
    
    with open(filepath, "wb") as f:
        f.write(audio_bytes)
        
    return send_file(filepath, mimetype="audio/mpeg")

@app.route('/get_profile', methods=['POST'])
def get_profile():
    data = request.json
    nombre = data.get("nombre", "").lower().strip()
    
    if nombre in PERFILES:
        return jsonify({
            "status": "ok", 
            "config": {"perfil": nombre, "permisos": PERFILES[nombre]["permisos"]}
        })
    return jsonify({"status": "error", "mensaje": "Acceso denegado. Perfil desconocido."})

@app.route('/get_mobile_update', methods=['GET'])
def get_mobile_update():
    """ Ruta para que el móvil descargue su propio código actualizado """
    try:
        # Debes crear este archivo 'blitzo_mobile_latest.py' con el código nuevo de main.py
        return send_file("blitzo_mobile_latest.py", as_attachment=True)
    except Exception as e:
        return jsonify({"status": "error", "mensaje": "No hay actualización disponible"}), 404

def perform_restart():
    print("REINICIANDO NUCLEO")
    def kill_and_reload():
        time.sleep(1)
        os.execv(sys.executable, [sys.executable] + sys.argv)
    threading.Thread(target=kill_and_reload).start()

@app.route('/restart', methods=['POST', 'GET'])
def restart_system():
    perform_restart()
    return jsonify({"status": "ok", "mensaje": "Reiniciando sistemas..."})

# --- INTERFAZ WEB ---
@app.route('/')
def home():
    return render_template('index.html')

# --- RECURSOS VISUALES PARA LA WEB ---
@app.route('/web_resource/<path:filename>')
def serve_web_resource(filename):
    # Solo permitimos archivos específicos de imagen para seguridad
    allowed_files = ["fondo.jpg", "logo.png", "blitzo3.png"]
    if filename not in allowed_files:
        return "Archivo no permitido", 403
        
    ruta = resource_path(filename)
    if os.path.exists(ruta):
        return send_file(ruta)
    return "Archivo no encontrado", 404

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000)) 
    
    print(" * [SISTEMA] El túnel Ngrok ahora es gestionado por el cliente bajo demanda.")

    print(f"NUCLEO ONLINE: Puerto {port}")
    
    # Filtro: Silenciar logs del poller para limpiar la consola
    log = logging.getLogger('werkzeug')
    log.addFilter(lambda record: '/blitzo_actions/poll' not in record.getMessage())

    # Aquí es donde estaba el error, hay que pasarle la variable 'port'
    app.run(host='0.0.0.0', port=port, debug=False)