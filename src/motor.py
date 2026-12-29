import json 
import logging
import os 
import sys 
import time 
from enum import Enum 

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, model_validator


# 0. CONFIGURACIÓN GENERAL

load_dotenv()  # lee el archivo .env y carga ANTHROPIC_API_KEY y MODELO

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.StreamHandler(),                             # muestra en la terminal
        logging.FileHandler("motor.log", encoding="utf-8"),  # y guarda en motor.log
    ],
)
log = logging.getLogger("motor")

logging.getLogger("httpx2").setLevel(logging.WARNING)  # oculta los "HTTP Request: POST..." de la librería

MODELO = os.getenv("MODELO", "claude-haiku-5-5")
MAX_TOKENS = 4096

# Precios publicados de Claude Haiku 5.5 (USD por 1 millón de tokens)
PRECIO_ENTRADA = 0.10
PRECIO_SALIDA = 0.50


# 1. CONTRATO DE DATOS -PYDANTIC-

class TipoConsulta(str, Enum):
    presupuesto = "presupuesto"
    consulta_stock = "consulta_stock"
    estado_cliente = "estado_cliente"
    fuera_de_tema = "fuera_de_tema"

class Unidad(str, Enum):
    unidad = "unidad"
    caja = "caja"
    metro = "metro"
    kg = "kg"
    litro = "litro"
    paquete = "paquete"
    rollo = "rollo"

class Entrada(BaseModel):
    """Lo que recibe el motor: quien consulta, para que cliente y que pidio"""
    id_vendedor: str = Field(pattern=r"^V-\d{2}$", description="Ej: V-07")
    id_cliente: str = Field(pattern=r"^C-\d{4}$", description="Ej: C-0412")
    pedido_texto: str = Field(min_length=10, max_length=3000)

class ItemPedido(BaseModel): 
    """Un renglon del pedido, tal cual lo interpreto el modelo"""
    descripcion: str = Field(min_length=3, max_length=120)
    cantidad: int = Field(ge=1, le=10000)
    unidad: Unidad
    dudoso: bool 

class Salida(BaseModel): 
    """Lo que devuelve el motor, ya validado"""
    tipo_consulta: TipoConsulta
    items: list[ItemPedido] = Field(max_length=60)
    requiere_humano: bool 
    confianza: float = Field(ge=0, le=1)
    observaciones: str =Field(max_length=300)

    @model_validator(mode="after")
    def revisar_coherencia(self): 
        if self.tipo_consulta == TipoConsulta.presupuesto and not self.items:
            raise ValueError("Un presupuesto tiene que traer al menos 1 item")
        if self.tipo_consulta == TipoConsulta.fuera_de_tema and self.items: 
            raise ValueError("Una consulta fuera de tema no trae items")
        return self


# 2. PROMPTS COMO PLANTILLAS SEPARADAS

PROMPT_SISTEMA = """Sos el asistente interno de los vendedores de FerreCentro, una distribuidora mayorista de ferretería de Córdoba, Argentina.
Tu tarea es leer el mensaje que un cliente le mandó al vendedor y convertirlo en datos ordenados.

Reglas:
1. Respondé SOLO con un objeto JSON válido. Sin texto antes ni después y sin bloques de código.
2. tipo_consulta: "presupuesto" si pide precio o cotización de productos; "consulta_stock" si pregunta si hay o tienen un producto, aunque mencione una cantidad, 
   siempre que NO pida precio; "estado_cliente" si pregunta por su cuenta corriente, deuda o habilitación; "fuera_de_tema" si no tiene relación con la ferretería.
3. items: un objeto por producto con descripcion, cantidad (número entero mayor o igual a 1), unidad (una de: unidad, caja, metro, kg, litro, paquete, rollo) y dudoso.
4. Marcá dudoso=true si el producto es ambiguo (falta medida, material o marca) o si tuviste que suponer la cantidad. Si no dice cantidad, poné 1 y marcá dudoso=true.
5. NUNCA inventes precios, códigos ni stock: todavía no tenés acceso al catálogo.
6. requiere_humano=true si hay algún ítem dudoso, si el mensaje es confuso o si es fuera de tema.
7. confianza: número entre 0 y 1 según qué tan seguro estás de tu interpretación.
8. observaciones: máximo 300 caracteres explicando qué hay que aclarar con el cliente ("" si no hace falta).
9. Si tipo_consulta es "fuera_de_tema" o "estado_cliente", items tiene que ser una lista vacía.

Formato exacto de la respuesta:
{"tipo_consulta": "presupuesto", "items": [{"descripcion": "...", "cantidad": 1, "unidad": "unidad", "dudoso": false}], "requiere_humano": false, "confianza": 0.9, "observaciones": ""}"""

PROMPT_USUARIO = """Vendedor: {id_vendedor}
Cliente: {id_cliente}
Mensaje del cliente:
<<<
{pedido_texto}
>>>"""

PROMPT_REINTENTO = """Tu respuesta anterior no pasó la validación. Errores: {errores}.
Respondé de nuevo SOLO con el JSON corregido, respetando el formato exacto."""


# 3. LLAMADA REAL AL MODELO

def llamar_modelo(mensajes: list[dict]) -> tuple[str, dict]:
    """Llama a la API de Anthropic y devuelve (texto, uso de tokens)."""
    cliente = anthropic.Anthropic()  # toma la clave de ANTHROPIC_API_KEY
    respuesta = cliente.messages.create(
        model=MODELO,
        max_tokens=MAX_TOKENS,
        system=PROMPT_SISTEMA,
        messages=mensajes,
    )
    texto = "".join(b.text for b in respuesta.content if b.type == "text")
    uso = {
        "tokens_entrada": respuesta.usage.input_tokens,
        "tokens_salida": respuesta.usage.output_tokens,
    }
    return texto, uso


def limpiar_json(texto: str) -> str:
    """Por si el modelo envuelve el JSON en ```json ... ```: nos quedamos con lo que va de { a }."""
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin == -1:
        return texto
    return texto[inicio:fin + 1]


# 4. MEDICIÓN

def calcular_costo(tokens_entrada: int, tokens_salida: int) -> float:
    """Costo en USD de una llamada, con los precios publicados del modelo."""
    return (tokens_entrada / 1_000_000 * PRECIO_ENTRADA
            + tokens_salida / 1_000_000 * PRECIO_SALIDA)


# 5. MANEJO DE ERRORES

def describir_error(err: dict) -> str:
    """Convierte un error de Pydantic en un texto corto: 'campo: motivo'."""
    campo = ".".join(str(parte) for parte in err["loc"])
    if not campo:  # errores que no son de un campo puntual
        campo = "json" if err["type"] == "json_invalid" else "coherencia_general"
    return f"{campo}: {err['msg']}"


def error_estructurado(tipo: str, detalle, **extra) -> dict:
    return {"ok": False, "tipo_error": tipo, "detalle": detalle, **extra}


def motor(entrada: Entrada) -> dict:
    """Corazón del sistema: arma el prompt, llama al modelo, valida, mide y reintenta."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        return error_estructurado("falta_api_key", "No se encontró ANTHROPIC_API_KEY en el archivo .env")

    mensajes = [{"role": "user", "content": PROMPT_USUARIO.format(**entrada.model_dump())}]
    tokens_entrada = tokens_salida = 0
    campos_fallidos = []
    inicio = time.perf_counter()

    for intento in (1, 2):  # intento original + 1 reintento
        try:
            texto, uso = llamar_modelo(mensajes)
        except anthropic.AuthenticationError:
            return error_estructurado("api_autenticacion", "La API key no es válida")
        except anthropic.RateLimitError:
            return error_estructurado("api_limite_uso", "Se alcanzó el límite de uso de la API; probá en un minuto")
        except anthropic.APIConnectionError:
            return error_estructurado("api_sin_conexion", "No hay conexión con la API de Anthropic")
        except anthropic.APIStatusError as e:
            return error_estructurado("api_error", f"La API respondió con código {e.status_code}")

        tokens_entrada += uso["tokens_entrada"]
        tokens_salida += uso["tokens_salida"]

        try:
            salida = Salida.model_validate_json(limpiar_json(texto))
            latencia_ms = (time.perf_counter() - inicio) * 1000
            log.info("Consulta validada en el intento %d (%.0f ms)", intento, latencia_ms)
            return {
                "ok": True,
                "salida": salida.model_dump(mode="json"),
                "intentos": intento,
                "tokens": {"entrada": tokens_entrada, "salida": tokens_salida},
                "costo_usd": round(calcular_costo(tokens_entrada, tokens_salida), 6),
                "latencia_ms": round(latencia_ms, 1),
            }
        except ValidationError as e:
            campos_fallidos = [describir_error(err) for err in e.errors()]
            log.warning("Intento %d: falló la validación -> %s", intento, campos_fallidos)
            mensajes += [
                {"role": "assistant", "content": texto or "(respuesta vacía)"},
                {"role": "user", "content": PROMPT_REINTENTO.format(errores="; ".join(campos_fallidos))},
            ]

    latencia_ms = (time.perf_counter() - inicio) * 1000
    return error_estructurado(
        "salida_invalida", "El modelo no devolvió una salida válida después de 2 intentos",
        campos_fallidos=campos_fallidos, intentos=2,
        tokens={"entrada": tokens_entrada, "salida": tokens_salida},
        costo_usd=round(calcular_costo(tokens_entrada, tokens_salida), 6),
        latencia_ms=round(latencia_ms, 1),
    )


def procesar(datos: dict) -> dict:
    """Valida la entrada y, si está bien, corre el motor."""
    try:
        entrada = Entrada(**datos)
    except ValidationError as e:
        campos = [describir_error(err) for err in e.errors()]
        log.warning("Entrada inválida -> %s", campos)
        return error_estructurado("entrada_invalida", "Los datos de entrada no cumplen el contrato",
                                  campos_fallidos=campos)
    return motor(entrada)


# EJECUCIÓN DE EJEMPLO
if __name__ == "__main__":
    if "--error" in sys.argv:
        datos = {"id_vendedor": "7", "id_cliente": "C-12", "pedido_texto": "hola"}
    else:
        datos = {
            "id_vendedor": "V-07",
            "id_cliente": "C-0412",
            "pedido_texto": "Buenas! Pasame precio de 3 cajas de tornillos autoperforantes 8x1, "
                            "10 metros de manguera de 1/2 y una pinza de punta.",
        }
    resultado = procesar(datos)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))