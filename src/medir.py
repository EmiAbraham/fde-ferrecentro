"""
Medición de la PE2: corre el motor sobre 5 consultas de FerreCentro
(una confusa y una fuera de tema), muestra la tabla y guarda resultados_pe2.csv.

Uso:
    python src/medir.py
"""

import csv
from motor import procesar

CONSULTAS = [
    {"etiqueta": "Presupuesto chico", "id_vendedor": "V-07", "id_cliente": "C-0412",
     "pedido_texto": "Hola, pasame precio de 2 cajas de tarugos del 8 y 1 rollo de cinta aisladora negra."},
    {"etiqueta": "Presupuesto grande", "id_vendedor": "V-07", "id_cliente": "C-1180",
     "pedido_texto": "Buen día, para la obra necesito cotizar: 50 bolsas de pegamento para cerámica, "
                     "20 llanas dentadas, 15 baldes albañil, 30 metros de manguera de nivel, "
                     "10 kg de clavos 2 pulgadas, 6 cintas métricas de 5 m y 4 niveles de aluminio de 60 cm."},
    {"etiqueta": "Consulta de stock", "id_vendedor": "V-03", "id_cliente": "C-0098",
     "pedido_texto": "Che, ¿tienen amoladoras de 115 mm? Necesitaría 3 para esta semana."},
    {"etiqueta": "Confusa", "id_vendedor": "V-03", "id_cliente": "C-0731",
     "pedido_texto": "pasame precio de lo de siempre más unas mechas y lo otro que te pedí la otra vez"},
    {"etiqueta": "Fuera de tema", "id_vendedor": "V-07", "id_cliente": "C-0412",
     "pedido_texto": "¿Viste el partido de Belgrano ayer? ¿Quién hizo el segundo gol?"},
]


def main():
    filas = []
    for numero, consulta in enumerate(CONSULTAS, start=1):
        etiqueta = consulta.pop("etiqueta")
        resultado = procesar(consulta)
        tokens = resultado.get("tokens", {"entrada": 0, "salida": 0})
        filas.append({
            "#": numero,
            "consulta": etiqueta,
            "valido": "Sí" if resultado["ok"] else f"No ({resultado['tipo_error']})",
            "tipo_detectado": resultado["salida"]["tipo_consulta"] if resultado["ok"] else "-",
            "tokens_entrada": tokens["entrada"],
            "tokens_salida": tokens["salida"],
            "costo_usd": resultado.get("costo_usd", 0.0),
            "latencia_ms": resultado.get("latencia_ms", 0.0),
        })

    n = len(filas)
    promedios = {
        "tokens_entrada": sum(f["tokens_entrada"] for f in filas) / n,
        "tokens_salida": sum(f["tokens_salida"] for f in filas) / n,
        "costo_usd": sum(f["costo_usd"] for f in filas) / n,
        "latencia_ms": sum(f["latencia_ms"] for f in filas) / n,
    }
    validadas = sum(1 for f in filas if f["valido"] == "Sí")

    print()
    print(f"{'#':<3}{'Consulta':<20}{'¿Validó?':<12}{'Tipo detectado':<17}"
          f"{'Tokens (ent/sal)':<18}{'Costo USD':<12}{'Latencia ms':<12}")
    print("-" * 94)
    for f in filas:
        print(f"{f['#']:<3}{f['consulta']:<20}{f['valido']:<12}{f['tipo_detectado']:<17}"
              f"{str(f['tokens_entrada']) + ' / ' + str(f['tokens_salida']):<18}"
              f"{f['costo_usd']:<12.6f}{f['latencia_ms']:<12.1f}")
    print("-" * 94)
    tokens_prom = "{:.0f} / {:.0f}".format(promedios["tokens_entrada"], promedios["tokens_salida"])
    validas_txt = "{}/{}".format(validadas, n)
    print(f"{'':<3}{'PROMEDIO':<20}{validas_txt:<12}{'':<17}{tokens_prom:<18}"
          f"{promedios['costo_usd']:<12.6f}{promedios['latencia_ms']:<12.1f}")

    with open("resultados_pe2.csv", "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=filas[0].keys())
        escritor.writeheader()
        escritor.writerows(filas)
    print("\nResultados guardados en resultados_pe2.csv")


if __name__ == "__main__":
    main()