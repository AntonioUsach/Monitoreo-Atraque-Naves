from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from typing import List
from email.message import EmailMessage
import smtplib
import urllib.request
import json
import os
import re

app = FastAPI(
    title="Atraque Naves TGN v3 - Monitoreo de Atraque Portuario TGN",
    description="API Serverless en Python para Vercel, Supabase (1 Hz) y envío de CSV por correo",
    version="3.0.0"
)

# =========================================================================
# BLOQUE DE CONEXIÓN POR CÓDIGO (SUPABASE Y CORREO SMTP)
# Configura estas variables en el servidor o directamente aquí.
# =========================================================================
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://mpsofjamgoqikjcykwij.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Im1wc29mamFtZ29xaWtqY3lrd2lqIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTM4ODQwNzgsImV4cCI6MjEwOTQ2MDA3OH0.Tmuzlg3Y9K-xp3unv_jDg91moF6862LJOawS7pUA-BE")

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS = os.environ.get("SMTP_PASS", "").replace(" ", "").strip()


class RegistroAtraqueV3(BaseModel):
    simulacion_id: str = Field(..., example="SIM-101")
    segundo: int = Field(..., ge=1)
    usuario_simulador: str
    tipo_buque: str
    eslora_m: float = Field(..., gt=0)
    peso_total_ton: float = Field(..., gt=0)
    velocidad_proa_cms: float = Field(..., ge=0)
    velocidad_popa_cms: float = Field(..., ge=0)
    angulo_proa_deg: float
    angulo_popa_deg: float
    distancia_proa_m: float = Field(..., ge=0)
    distancia_popa_m: float = Field(..., ge=0)
    energia_cinetica_distribuida_knm: float = Field(..., ge=0)
    energia_defensa_1_knm: float = Field(0.0, ge=0)
    energia_defensa_2_knm: float = Field(0.0, ge=0)
    energia_defensa_3_knm: float = Field(0.0, ge=0)
    energia_defensa_4_knm: float = Field(0.0, ge=0)
    energia_defensa_5_knm: float = Field(0.0, ge=0)
    energia_defensa_6_knm: float = Field(0.0, ge=0)
    energia_defensa_7_knm: float = Field(0.0, ge=0)
    energia_defensa_8_knm: float = Field(0.0, ge=0)
    estado_atraque: str


class SolicitudEnvioCsv(BaseModel):
    correo_destino: str
    nombre_simulacion: str
    csv_contenido: str


@app.get("/", response_class=HTMLResponse)
def servir_panel_v3():
    """Sirve la app inyectando desde código las credenciales de Supabase."""
    ruta_html = os.path.join(os.path.dirname(__file__), "simulador.html")
    if not os.path.exists(ruta_html):
        return "<h1>Atraque Naves TGN v3 Activo</h1>"

    with open(ruta_html, "r", encoding="utf-8") as f:
        html = f.read()
    if SUPABASE_URL:
        html = html.replace('SUPABASE_URL: "",', f'SUPABASE_URL: "{SUPABASE_URL}",')
    if SUPABASE_KEY:
        html = html.replace('SUPABASE_ANON_KEY: ""', f'SUPABASE_ANON_KEY: "{SUPABASE_KEY}"')
    return html


@app.post("/api/guardar_simulacion")
def guardar_simulacion_supabase(registros: List[RegistroAtraqueV3]):
    """Guarda el lote de registros (1 Hz) en la tabla registros_atraque de Supabase."""
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise HTTPException(status_code=400, detail="Configura SUPABASE_URL y SUPABASE_KEY en Vercel o api/index.py")

    endpoint = f"{SUPABASE_URL.rstrip('/')}/rest/v1/registros_atraque"
    payload = json.dumps([r.dict() for r in registros]).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Prefer": "return=representation"
        }
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


@app.get("/api/salud_smtp")
def salud_smtp():
    """Verifica si las variables SMTP están cargadas en Vercel o servidor local."""
    return {
        "smtp_configurado": bool(SMTP_USER and SMTP_PASS),
        "smtp_host": SMTP_HOST,
        "smtp_port": SMTP_PORT,
        "smtp_user_definido": bool(SMTP_USER)
    }


@app.post("/api/enviar_csv")
def enviar_csv_correo(solicitud: SolicitudEnvioCsv):
    """Envía el archivo Excel en formato CSV adjunto al correo indicado por el usuario."""
    if not SMTP_USER or not SMTP_PASS:
        return {
            "status": "csv_descargado_sin_smtp",
            "detalle": "Configura SMTP_USER y SMTP_PASS en las variables de entorno de Vercel o en api/index.py."
        }

    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", (solicitud.nombre_simulacion or "simulacion_atraque").strip()) or "simulacion_atraque"

    msg = EmailMessage()
    msg["Subject"] = f"Registro de Simulación de Atraque - {solicitud.nombre_simulacion}"
    msg["From"] = SMTP_USER
    msg["To"] = solicitud.correo_destino.strip()
    msg.set_content(
        f"Adjunto se envía el archivo Excel (CSV) correspondiente a la simulación '{solicitud.nombre_simulacion}' generada en Atraque Naves TGN."
    )
    msg.add_attachment(
        solicitud.csv_contenido.encode("utf-8"),
        maintype="text",
        subtype="csv",
        filename=f"{safe_name}.csv"
    )

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al enviar correo SMTP: {exc}")

    return {"status": "enviado", "destino": solicitud.correo_destino}
