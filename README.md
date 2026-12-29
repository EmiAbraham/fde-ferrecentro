# fde-ferrecentro

Asistente de presupuestos para los vendedores de **FerreCentro**, una distribuidora mayorista de ferretería de Córdoba.
Proyecto del curso de Forward Deployed Engineer (Coderhouse)

## Estado actual: Pre-Entrega 2 (`git tag pe2`)

El motor (`src/motor.py`) recibe el mensaje que un cliente le mandó a un vendedor, se lo pasa a Claude (Anthropic)
y devuelve el pedido ordenado y validado con Pydantic, junto con los tokens, el costo en USD y la latencia en ms.

- Si la entrada no cumple el contrato, no llama al modelo y devuelve los campos que fallaron.
- Si la respuesta del modelo no es válida, registra qué campo falló, reintenta una vez y, si vuelve a fallar, devuelve un error estructurado.
- Captura los errores de la API: clave inválida, límite de uso y falta de conexión.

## Requisitos

- Python 3.10 o superior
- Una API key de Anthropic (https://console.anthropic.com) con crédito cargado

## Cómo correrlo desde un clon limpio (Windows / PowerShell)

```powershell
git clone https://github.com/EmiAbraham/fde-ferrecentro
cd fde-ferrecentro
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Abrí `.env` y pegá tu clave en `ANTHROPIC_API_KEY=`. Después:

```powershell
python src/motor.py           # ejecución de ejemplo (exitosa)
python src/motor.py --error   # ejecución con error (entrada inválida)
python src/medir.py           # medición de 5 consultas -> resultados_pe2.csv
```

En macOS / Linux: `source .venv/bin/activate` y `cp .env.example .env`.

## Estructura

```
fde-ferrecentro/
├── README.md
├── requirements.txt
├── .env.example        # nombres de variables, sin valores
├── .gitignore          # incluye .env
├── resultados_pe2.csv  # medición de las 5 consultas
└── src/
    ├── motor.py        # contrato, prompts, llamada al modelo, medición y errores
    └── medir.py        # corre 5 consultas y arma la tabla de medición
```

## Contrato de datos

- **Entrada:** `id_vendedor` (patrón `V-00`), `id_cliente` (patrón `C-0000`), `pedido_texto` (10 a 3000 caracteres).
- **Salida:** `tipo_consulta` (presupuesto / consulta_stock / estado_cliente / fuera_de_tema), `items` (descripción, cantidad de 1 a 10000, unidad, dudoso), `requiere_humano`, `confianza` (0 a 1), `observaciones` (máx. 300 caracteres).
- **Regla de coherencia:** un presupuesto trae al menos 1 ítem; una consulta fuera de tema no trae ítems.

## Medición (PE2)

| Indicador | Promedio de 5 consultas |
|---|---|
| Consultas validadas | 5/5 |
| Tipo de consulta bien detectado | 5/5 |
| Tokens (entrada / salida) | 838 / 567 |
| Costo por consulta | 0,000367 USD |
| Latencia | 3,1 s |

Modelo: Claude Haiku 5.5 (USD 0,10 por millón de tokens de entrada y 0,50 de salida).