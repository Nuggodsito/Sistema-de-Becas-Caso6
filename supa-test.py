import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()

db_url = os.getenv("DATABASE_URL")

# Ocultamos la contraseña en la consola por seguridad al imprimir la URL
if db_url:
    print("Intentando conectar a:", db_url.split("@")[-1] if "@" in db_url else "URL no válida")
else:
    print("ERROR: No se encontró la variable DATABASE_URL en el archivo .env")

try:
    engine = create_engine(db_url)
    with engine.connect() as conn:
        resultado = conn.execute(text("SELECT 1"))
        print("\n✅ ¡CONEXIÓN EXITOSA CON SUPABASE!")
except Exception as e:
    print("\n❌ FALLO LA CONEXIÓN. DETALLE DEL ERROR:")
    print(e)