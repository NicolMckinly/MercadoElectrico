"""
Modulo: precio_escasez_manual.py
Ubicacion: API/precio_escasez_manual.py

Lee el archivo precio_escasez_manual.txt (en la carpeta principal
del proyecto), donde se escribe a mano el Precio Marginal de Escasez
(PME) de cada mes, tomado del Excel "PrecioEscasez" que publica XM en:
https://www.xm.com.co/transacciones/cargo-por-confiabilidad/precio-de-escasez

Por que existe: XM publica el PME del mes siguiente en ese Excel a
finales del mes anterior, pero en su API diaria el valor del mes
nuevo aparece varios dias despues. Con este archivo el informe
muestra el valor correcto desde el primer dia del mes.

Formato de cada linea del archivo:   AAAA-MM = valor
"""

import os

CARPETA_PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA_ARCHIVO_MANUAL = os.path.join(CARPETA_PROYECTO, "precio_escasez_manual.txt")


def leer_valores_manuales():
    """
    Devuelve un diccionario {"AAAA-MM": valor} con los valores del
    archivo. Las lineas mal escritas se ignoran (y se avisa).
    """
    valores = {}

    if not os.path.exists(RUTA_ARCHIVO_MANUAL):
        return valores

    with open(RUTA_ARCHIVO_MANUAL, "r", encoding="utf-8") as archivo:
        for numero_linea, linea in enumerate(archivo, start=1):
            linea = linea.strip()
            if linea == "" or linea.startswith("#"):
                continue

            try:
                mes_texto, valor_texto = linea.split("=")
                mes_texto = mes_texto.strip()
                valor_texto = valor_texto.strip().replace(",", ".")

                anio, mes = mes_texto.split("-")
                if len(anio) != 4 or not (1 <= int(mes) <= 12):
                    raise ValueError("mes invalido")

                valores[anio + "-" + str(int(mes)).zfill(2)] = float(valor_texto)
            except Exception:
                print("AVISO: linea " + str(numero_linea) + " de precio_escasez_manual.txt "
                      "no tiene el formato AAAA-MM = valor y se ignoro: " + linea)

    return valores


def obtener_precio_escasez_manual_del_mes(fecha):
    """
    Devuelve el valor manual del mes de la fecha dada, o None si
    no se escribio ninguno para ese mes.
    """
    clave = fecha.strftime("%Y-%m")
    return leer_valores_manuales().get(clave)
