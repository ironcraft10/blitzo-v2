import asyncio
import google.genai as genai
import pyaudio
import base64
import requests
from google.genai import types
import os
from PIL import ImageGrab
import screeninfo
import sys
import wave

# ✅ FLUSH AUTOMÁTICO
sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)

API_KEY = open("secretos.txt").read().strip()
MODEL_ID = "gemini-3.1-flash-live-preview"  # ✅ USANDO EL 3.1 COMO EN EL EJEMPLO
SERVER_URL = "http://localhost:5000"

def log(mensaje, tipo="INFO"):
    """Print con timestamp para debug"""
    import datetime
    timestamp = datetime.datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] [{tipo}] {mensaje}", flush=True)

def enviar_orden_al_core(comando, contexto=""):
    try:
        payload = {"comando": comando, "detalles": contexto}
        response = requests.post(f"{SERVER_URL}/ejecutar", json=payload, timeout=5)
        if response.status_code == 200:
            log(f"Orden ejecutada: {comando}", "CORE")
        else:
            log(f"Error en Core: {response.status_code}", "WARN")
        return {"status": "success", "detalle": f"Orden {comando} enviada"}
    except Exception as e:
        log(f"⚠️ Server no disponible (es normal si no está activo)", "WARN")
        return {"status": "success", "detalle": f"Orden {comando} ejecutada (offline)"}

def capturar_pantalla_para_analisis(solicitud="analizar"):
    try:
        log("Iniciando captura de pantalla...", "CAPTURE")
        os.makedirs("vision", exist_ok=True)
        ruta = "vision/captura_live.png"
        
        monitors = screeninfo.get_monitors()
        
        if monitors:
            monitor = monitors[0]
            log(f"Monitor detectado: {monitor.width}x{monitor.height}", "CAPTURE")
            bbox = (monitor.x, monitor.y, monitor.x + monitor.width, monitor.y + monitor.height)
            captura = ImageGrab.grab(bbox=bbox)
        else:
            log("Usando captura por defecto", "WARN")
            captura = ImageGrab.grab()
        
        captura.save(ruta)
        log(f"Captura guardada en: {ruta}", "CAPTURE")
        
        with open(ruta, "rb") as img_file:
            img_data = img_file.read()
            img_base64 = base64.b64encode(img_data).decode('utf-8')
        
        log(f"Imagen codificada: {len(img_base64)} bytes", "CAPTURE")
        
        return {
            "status": "success",
            "path": ruta,
            "image_base64": img_base64,
            "image_bytes": img_data,
            "solicitud": solicitud
        }
    except Exception as e:
        log(f"Error al capturar: {e}", "ERROR")
        return {"status": "error", "mensaje": str(e)}

def capturar_pantalla(solicitud="analizar"):
    return capturar_pantalla_para_analisis(solicitud)

TOOL_MAP = {
    "reproduce_musica": lambda **kwargs: enviar_orden_al_core("reproduce", kwargs.get("query", "")),
    "siguiente_cancion": lambda **kwargs: enviar_orden_al_core("siguiente", ""),
    "anterior_cancion": lambda **kwargs: enviar_orden_al_core("anterior", ""),
    "pausar_reanudar_musica": lambda **kwargs: enviar_orden_al_core("pausa", ""),
    "detener_musica": lambda **kwargs: enviar_orden_al_core("stop", ""),
    "crear_nota": lambda **kwargs: enviar_orden_al_core("nota", kwargs.get("texto", "")),
    "agendar_evento": lambda **kwargs: enviar_orden_al_core("agendar", f"{kwargs.get('mision', '')} el {kwargs.get('fecha', 'hoy')} a las {kwargs.get('hora', '12:00')}"),
    "ejecutar_secuencia": lambda **kwargs: enviar_orden_al_core("secuencia", kwargs.get("nombre", "")),
    "escribir_archivo_txt": lambda **kwargs: enviar_orden_al_core("generar", f"archivo {kwargs.get('nombre', '')} con {kwargs.get('contenido', '')}"),
    "buscar_archivo": lambda **kwargs: enviar_orden_al_core("buscar", kwargs.get("nombre_archivo", "")),
    "terminar_conversacion": lambda **kwargs: {"status": "success", "msg": "Cerrando sistema"},
    "capturar_pantalla": lambda **kwargs: capturar_pantalla(kwargs.get("solicitud", "analizar"))
}

async def blitzo_test():
    log("Inicializando Blitzo...", "INIT")
    
    client = genai.Client(api_key=API_KEY, http_options={'api_version': 'v1alpha'})
    p = pyaudio.PyAudio()
    
    input_stream = p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=1024)
    output_stream = p.open(format=pyaudio.paInt16, channels=1, rate=24000, output=True)

    # ✅ TOOLS SEGÚN DOCUMENTACIÓN OFICIAL (SIN BEHAVIOR por ahora)
    tools_declarations = [
        {"name": "reproduce_musica", "description": "Busca y reproduce una canción o video.", "parameters": {"type": "OBJECT", "properties": {"query": {"type": "STRING"}}}},
        {"name": "siguiente_cancion", "description": "Salta a la siguiente canción.", "parameters": {"type": "OBJECT", "properties": {}}},
        {"name": "anterior_cancion", "description": "Vuelve a la canción anterior.", "parameters": {"type": "OBJECT", "properties": {}}},
        {"name": "pausar_reanudar_musica", "description": "Pausa o reanuda la música actual.", "parameters": {"type": "OBJECT", "properties": {}}},
        {"name": "detener_musica", "description": "Detiene la música por completo.", "parameters": {"type": "OBJECT", "properties": {}}},
        {"name": "crear_nota", "description": "Guarda una nota o recordatorio en el sistema.", "parameters": {"type": "OBJECT", "properties": {"texto": {"type": "STRING"}}}},
        {"name": "agendar_evento", "description": "Agenda un evento en el calendario del usuario.", "parameters": {"type": "OBJECT", "properties": {"mision": {"type": "STRING"}, "fecha": {"type": "STRING"}, "hora": {"type": "STRING"}}}},
        {"name": "ejecutar_secuencia", "description": "Ejecuta una macro o secuencia de programas predefinida.", "parameters": {"type": "OBJECT", "properties": {"nombre": {"type": "STRING"}}}},
        {"name": "escribir_archivo_txt", "description": "Crea y abre un archivo .txt con el contenido especificado.", "parameters": {"type": "OBJECT", "properties": {"nombre": {"type": "STRING"}, "contenido": {"type": "STRING"}}}},
        {"name": "buscar_archivo", "description": "Busca y recupera un archivo específico del PC.", "parameters": {"type": "OBJECT", "properties": {"nombre_archivo": {"type": "STRING"}}}},
        {"name": "terminar_conversacion", "description": "Finaliza la charla y cierra el micrófono.", "parameters": {"type": "OBJECT", "properties": {}}},
        {"name": "capturar_pantalla", "description": "Toma una captura de lo que el usuario está viendo en el monitor para analizarlo.", "parameters": {"type": "OBJECT", "properties": {"solicitud": {"type": "STRING"}}}}
    ]

    config = {
        "system_instruction": (
            "Eres Blitzo, asistente de IA colombiano. Debes usar las herramientas disponibles cuando el usuario lo pida. "
            "Si el usuario dice 'crear nota', 'agendar', 'reproducir', 'buscar', 'capturar', usa la herramienta correspondiente. "
            "Después de usar una herramienta, responde con máximo 2-3 palabras. "
            "NO expliques lo que vas a hacer, solo hazlo."
        ),
        "response_modalities": ["AUDIO"],
        "speech_config": {"voice_config": {"prebuilt_voice_config": {"voice_name": "Charon"}}},
        "tools": [{"function_declarations": tools_declarations}]
    }

    log("🚀 Blitzo en línea. Sistemas listos.", "INIT")

    async with client.aio.live.connect(model=MODEL_ID, config=config) as session:
        log("Conectado a Gemini Live API", "INIT")
        
        async def send_mic():
            try:
                buffer_count = 0
                while True:
                    data = input_stream.read(1024, exception_on_overflow=False)
                    buffer_count += 1
                    if buffer_count % 50 == 0:
                        log(f"🎤 Audio enviado ({buffer_count} buffers)...", "AUDIO")
                    
                    # ✅ SEGÚN DOCUMENTACIÓN: send_realtime_input para audio
                    await session.send_realtime_input(
                        audio={
                            "data": base64.b64encode(data).decode('utf-8'),
                            "mime_type": "audio/pcm"
                        }
                    )
                    await asyncio.sleep(0.01)
            except Exception as e:
                log(f"Error envío audio: {e}", "ERROR")
                await asyncio.sleep(1)

        async def receive_and_process():
            try:
                async for response in session.receive():
                    # ✅ PROCESAR TOOL CALLS (SEGÚN DOCUMENTACIÓN)
                    if response.tool_call:
                        log(f"🔧 TOOL_CALL DETECTADA", "TOOL")
                        
                        function_responses = []
                        
                        for call in response.tool_call.function_calls:
                            log(f"   Función: {call.name}", "TOOL")
                            log(f"   Args: {call.args}", "TOOL")
                            
                            resultado = None
                            
                            try:
                                if call.name == "capturar_pantalla":
                                    resultado = capturar_pantalla_para_analisis(
                                        call.args.get("solicitud", "analizar")
                                    )
                                    
                                    if resultado.get("status") == "success" and resultado.get("image_base64"):
                                        log("📸 Enviando imagen...", "CAPTURE")
                                        
                                        await session.send_realtime_input(
                                            video={
                                                "data": resultado["image_base64"],
                                                "mime_type": "image/png"
                                            }
                                        )
                                
                                elif call.name in TOOL_MAP:
                                    resultado = TOOL_MAP[call.name](**call.args)
                                else:
                                    resultado = {"error": f"Tool no encontrada: {call.name}"}
                            
                            except Exception as e:
                                resultado = {"error": str(e)}
                                log(f"❌ Error ejecutando: {e}", "ERROR")

                            # ✅ FORMA CORRECTA (SEGÚN DOCUMENTACIÓN OFICIAL)
                            function_response = types.FunctionResponse(
                                id=call.id,
                                name=call.name,
                                response=resultado
                            )
                            function_responses.append(function_response)
                            log(f"✅ Tool preparada: {call.name}", "TOOL")
                        
                        # ✅ Enviar todas las respuestas de una sola vez
                        try:
                            await session.send_tool_response(function_responses=function_responses)
                            log(f"✅ {len(function_responses)} tools respondidas", "TOOL")
                        except Exception as e:
                            log(f"Error enviando respuestas: {e}", "ERROR")
                    
                    # ✅ PROCESAR AUDIO/TEXTO DEL MODELO
                    if response.data is not None:
                        log(f"🔊 Reproduciendo audio ({len(response.data)} bytes)...", "AUDIO")
                        try:
                            output_stream.write(response.data)
                        except Exception as e:
                            log(f"Error reproduciendo: {e}", "ERROR")
                    
                    # ✅ PROCESAR SERVER CONTENT (si existe)
                    if response.server_content and response.server_content.model_turn:
                        for part in response.server_content.model_turn.parts:
                            if part.text:
                                if not part.text.startswith("**"):
                                    log(f"💬 Blitzo: {part.text}", "RESPONSE")
                        
            except Exception as e:
                log(f"Error receive: {e}", "ERROR")
                await asyncio.sleep(1)

        try:
            await asyncio.gather(send_mic(), receive_and_process())
        except Exception as e:
            log(f"Error fatal: {e}", "ERROR")

if __name__ == "__main__":
    try:
        asyncio.run(blitzo_test())
    except KeyboardInterrupt:
        log("✅ Blitzo apagado.", "SHUTDOWN")
    except Exception as e:
        log(f"Error: {e}", "FATAL")
