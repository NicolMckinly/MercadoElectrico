"""
Modulo: precio_escasez_excel.py
Ubicacion: API/precio_escasez_excel.py

Descarga el Excel "PrecioEscasez" que XM publica en:
https://www.xm.com.co/transacciones/cargo-por-confiabilidad/precio-de-escasez
y lee de ahi el Precio Marginal de Escasez (fila "PME", columna VALOR)
y el mes al que corresponde (del titulo: "...para el mes de Diciembre
de 2026...").

Por que existe: XM publica en ese Excel el valor del mes siguiente a
finales del mes anterior (ej: el de diciembre el 29 de noviembre),
mientras que en su API diaria el mes nuevo aparece varios dias tarde.

Como descarga: abre la pagina en un Chrome automatico (sin ventana) y
hace clic en "Descargar", igual que una persona. Usa las mismas
funciones del descargador de Limitacion de Suministro, que ya funciona
con el explorador de archivos de XM (que vive dentro de Shadow DOM).
"""

import os
import re
import sys
import glob
import time
import tempfile
from datetime import datetime

CARPETA_PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(CARPETA_PROYECTO, "LimitacionSuministro"))

URL_PRECIO_ESCASEZ = "https://www.xm.com.co/transacciones/cargo-por-confiabilidad/precio-de-escasez"
TEXTO_FILA_ARCHIVO = "precioescasez"

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


def _descargar_excel(carpeta_destino):
    """Abre la pagina de XM, hace clic en Descargar y devuelve la ruta del archivo."""
    from descargar_archivos import (
        _crear_navegador, _cerrar_popup_si_aparece, _buscar_botones_descarga,
        _esperar_archivo_descargado, _guardar_diagnostico, _titulo_indica_falla_pasajera,
    )

    navegador = _crear_navegador(carpeta_destino)
    try:
        for intento in range(1, 4):
            navegador.get(URL_PRECIO_ESCASEZ)
            time.sleep(3)
            if not _titulo_indica_falla_pasajera(navegador):
                break
            print("Intento " + str(intento) + ": XM respondio '" + navegador.title + "', reintentando en 20 s...")
            time.sleep(20)

        _cerrar_popup_si_aparece(navegador)
        botones = _buscar_botones_descarga(navegador)

        boton = None
        for entrada in botones:
            texto_fila = entrada.get("textoFila", "").lower().replace(" ", "")
            if TEXTO_FILA_ARCHIVO in texto_fila and ".zip" not in texto_fila:
                boton = entrada.get("elemento")
                break
        if boton is None:
            _guardar_diagnostico(navegador, sufijo="_escasez")
            raise RuntimeError("No se encontro la fila 'PrecioEscasez' en la pagina de XM.")

        archivos_antes = set(glob.glob(os.path.join(carpeta_destino, "*")))
        boton.click()
        return _esperar_archivo_descargado(carpeta_destino, archivos_antes)
    finally:
        navegador.quit()


def _leer_hojas(ruta):
    """Lee todas las hojas del archivo sin encabezados, sea .xls, .xlsx o HTML disfrazado."""
    import pandas as pd
    try:
        return list(pd.read_excel(ruta, sheet_name=None, header=None).values())
    except Exception as error_excel:
        try:
            return pd.read_html(ruta, header=None)
        except Exception:
            raise error_excel


def _a_numero(celda):
    if celda is None:
        return None
    if isinstance(celda, (int, float)):
        return None if celda != celda else float(celda)  # descarta NaN
    texto = str(celda).strip().replace(",", "")
    try:
        return float(texto)
    except ValueError:
        return None


def leer_pme_de_excel(ruta):
    """
    Devuelve (anio, mes, valor_pme) leidos del Excel de XM.
    El mes sale del titulo "...para el mes de <Mes> de <Año>...".
    """
    anio = mes = valor = None

    for hoja in _leer_hojas(ruta):
        for _, fila in hoja.iterrows():
            celdas = list(fila.values)
            textos = [str(c).strip() for c in celdas if c is not None and str(c) != "nan"]

            if anio is None:
                for texto in textos:
                    encontrado = re.search(r"mes de\s+([A-Za-záéíóú]+)\s+de\s+(\d{4})", texto, re.IGNORECASE)
                    if encontrado and encontrado.group(1).lower() in MESES:
                        mes = MESES[encontrado.group(1).lower()]
                        anio = int(encontrado.group(2))

            if valor is None and any(t.upper() == "PME" for t in textos):
                numeros = [n for n in (_a_numero(c) for c in celdas) if n is not None]
                if numeros:
                    valor = numeros[-1]

        if valor is not None and anio is not None:
            break

    if valor is None or anio is None:
        raise ValueError("No se encontro el PME o el mes en el Excel (anio=" + str(anio) + ", valor=" + str(valor) + ").")

    return anio, mes, valor


def obtener_precio_escasez_excel():
    """
    Descarga el Excel y devuelve (anio, mes, valor_pme), o (None, None, None)
    si algo falla (en ese caso el informe sigue con el valor de la API).
    """
    try:
        carpeta = tempfile.mkdtemp(prefix="escasez_xm_")
        ruta = _descargar_excel(carpeta)
        print("Excel de Precio de Escasez descargado: " + os.path.basename(ruta))
        return leer_pme_de_excel(ruta)
    except Exception as error:
        print("No se pudo obtener el Precio de Escasez desde el Excel de XM: " + str(error))
        return None, None, None


if __name__ == "__main__":
    print(obtener_precio_escasez_excel())
