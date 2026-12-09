# =====================================================================
# descargar_bec.py  —  EL ROBOT QUE VA POR LOS DATOS AL BEC
# ---------------------------------------------------------------------
# Hace exactamente lo mismo que tú haces a mano, pero solo, y para DOS
# tableros: el del mercado primario y el del mercado secundario.
#
# MERCADO PRIMARIO
#   1. Abre la página "Información de Suministro" (primario).
#   2. Encuentra el tablero de Power BI y trabaja dentro de él.
#   3. Hace clic en la pestaña "Puntos".
#   4. En la "Tabla de resultados": "…" → "Exportar datos" → "Exportar".
#   5. Revisa el archivo y lo guarda como datos/puntos.xlsx.
#
# MERCADO SECUNDARIO
#   Igual, pero en vez de la pestaña "Puntos" (no tiene), ESCRIBE EL RANGO
#   DE FECHAS, porque ese tablero viene configurado solo con un año.
#   Lo guarda como datos/secundario.xlsx.
#
# Si un mercado falla, el otro sigue. Al final deja una notita
# (estado_descarga.json) que dice cómo le fue con cada uno, para que el
# reporte avise si algún dato no se pudo actualizar.
#
# Usa "Playwright": una herramienta que maneja un navegador Chrome
# invisible (sin pantalla), como si un fantasma usara el mouse.
# En cada paso toma una FOTO en la carpeta capturas/.
#
# Uso:   python descargar_bec.py                    (los dos mercados)
#        python descargar_bec.py --solo secundario  (solo uno)
# =====================================================================

import argparse
import json
import os
import re
import shutil
import sys
from datetime import date
from urllib.parse import urljoin   # completa direcciones incompletas

from playwright.sync_api import sync_playwright

import config
from generar_reporte import leer_excel_bec, leer_excel_secundario

CARPETA_FOTOS = "capturas"
ARCHIVO_ESTADO = "estado_descarga.json"

# Tiempos de espera, en milisegundos (1000 = 1 segundo). Power BI es lento
# para cargar, así que le damos bastante paciencia.
ESPERA_LARGA = 120_000
ESPERA_CORTA = 15_000

# Textos que busca el robot. Usamos "expresiones regulares" (re.compile):
# son como un molde que acepta varias formas de escribir lo mismo. Así
# funciona aunque Power BI salga en español o en inglés.
TEXTO_MAS_OPCIONES = re.compile(r"más opciones|more options", re.IGNORECASE)
TEXTO_EXPORTAR_DATOS = re.compile(r"exportar datos|export data", re.IGNORECASE)
TEXTO_BOTON_EXPORTAR = re.compile(r"^\s*(exportar|export)\s*$", re.IGNORECASE)


class Foto:
    """Lleva la cuenta de las fotos: 01_..., 02_..., 03_..."""

    def __init__(self, pagina, prefijo):
        self.pagina = pagina
        self.prefijo = prefijo          # "primario" o "secundario"
        self.numero = 0
        os.makedirs(CARPETA_FOTOS, exist_ok=True)

    def tomar(self, nombre):
        self.numero += 1
        ruta = os.path.join(CARPETA_FOTOS, f"{self.prefijo}_{self.numero:02d}_{nombre}.png")
        try:
            self.pagina.screenshot(path=ruta, full_page=True)
            print(f"   foto: {ruta}")
        except Exception as error:          # si la foto falla, no detenemos al robot
            print(f"   (no pude tomar la foto {nombre}: {error})")


def encontrar_tablero(pagina):
    """Busca el tablero de Power BI dentro de la página del BEC.

    El tablero no está escrito en la página: está "pegado" con un marco
    (un <iframe>), como una foto pegada en un cuaderno. Devolvemos dos cosas:
      - el marco, para trabajar DENTRO de la página del BEC (plan A);
      - su dirección, por si toca abrir el tablero aparte (plan B).
    """
    pagina.wait_for_selector("iframe", timeout=ESPERA_LARGA)
    for marco in pagina.locator("iframe").all():
        direccion = marco.get_attribute("src") or ""
        if "powerbi" in direccion.lower():
            marco.scroll_into_view_if_needed()
            # Si la dirección viene incompleta ("/reporte..."), la completamos
            # con la de la página, como poner la ciudad a una dirección.
            return marco, urljoin(pagina.url, direccion)
    raise RuntimeError("No encontré el tablero de Power BI en la página.")


def esperar_tabla(tablero, espera, ancla="Tabla de resultados"):
    """Espera a que aparezca en el tablero el texto que marca la tabla.

    En los tableros de contratos es el título "Tabla de resultados"; en el de
    energía inyectada (que no tiene título) es un encabezado de la tabla.
    """
    tablero.get_by_text(ancla, exact=True).last.wait_for(timeout=espera)


def abrir_tablero(pagina, foto, ancla="Tabla de resultados"):
    """Deja el tablero listo para trabajar. Tiene un plan A y un plan B.

    Plan A: trabajar DENTRO de la página del BEC. Algunos tableros solo
    funcionan ahí, porque la página les da la "llave" para abrirse (como un
    control remoto que solo sirve con su televisor).
    Plan B: si el plan A no funciona, abrir el tablero aparte, en su
    propia pestaña.

    Devuelve "tablero": el lugar donde el robot buscará botones y textos.
    """
    marco, direccion = encontrar_tablero(pagina)
    tablero = marco.content_frame          # "mirar dentro del marco"
    try:
        print("   plan A: trabajar dentro de la página del BEC...")
        esperar_tabla(tablero, ESPERA_LARGA, ancla)
        foto.tomar("tablero_dentro_de_la_pagina")
        return tablero
    except Exception:
        foto.tomar("plan_A_no_funciono")
        print("   el plan A no funcionó; plan B: abrir el tablero aparte...")
    pagina.goto(direccion, timeout=ESPERA_LARGA)
    esperar_tabla(pagina, ESPERA_LARGA, ancla)
    foto.tomar("tablero_aparte")
    return pagina


def ir_a_pestana_puntos(pagina, tablero, foto):
    """Hace clic en la pestaña "Puntos" (abajo del tablero)."""
    pestana = tablero.get_by_text("Puntos", exact=True).last
    pestana.click(timeout=ESPERA_LARGA)
    # Esperamos a que la tabla muestre nombres de puntos reales (no "Nacional").
    pagina.wait_for_timeout(8_000)
    foto.tomar("pestana_puntos")


def rango_permitido(cajita):
    """Lee el rango de fechas que el tablero permite, si lo anuncia.

    El tablero del BEC dice, por ejemplo: "Intervalo de entrada disponible
    01/01/2024 a 28/10/2026". Si encontramos eso, devolvemos las dos fechas.
    """
    texto = cajita.get_attribute("aria-label") or ""
    fechas = re.findall(r"(\d{1,2})/(\d{1,2})/(\d{4})", texto)
    if len(fechas) >= 2:
        (d1, m1, a1), (d2, m2, a2) = fechas[-2], fechas[-1]
        return date(int(a1), int(m1), int(d1)), date(int(a2), int(m2), int(d2))
    return None


def poner_fechas(pagina, tablero, foto, desde, hasta):
    """Escribe el rango de fechas en las dos cajitas del tablero.

    Lecciones aprendidas en la primera prueba real:
      - Al presionar Enter se abre un CALENDARIO que tapa la otra cajita.
        Por eso cerramos el calendario con la tecla Escape.
      - No hacemos clic en las cajitas: escribimos directamente en ellas
        (así nada que esté encima nos estorba).
      - Respetamos el rango que el tablero permite.
    """
    patron_fecha = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")
    cajitas = []
    for _ in range(30):                       # esperamos hasta ~30 s a que aparezcan
        # Primero buscamos las cajitas por su nombre interno de Power BI;
        # si no, cualquier cajita que tenga una fecha escrita.
        cajitas = [c for c in tablero.locator("input.date-slicer-input").all() if c.is_visible()]
        if len(cajitas) < 2:
            cajitas = [c for c in tablero.locator("input").all()
                       if c.is_visible() and patron_fecha.match((c.input_value() or "").strip())]
        if len(cajitas) >= 2:
            break
        pagina.wait_for_timeout(1_000)
    if len(cajitas) < 2:
        raise RuntimeError("No encontré las dos cajitas del rango de fechas.")

    # Ajustamos las fechas al rango que permite el tablero.
    permitido = rango_permitido(cajitas[1]) or rango_permitido(cajitas[0])
    if permitido:
        desde, hasta = max(desde, permitido[0]), min(hasta, permitido[1])
        print(f"   el tablero permite de {permitido[0]:%d/%m/%Y} a {permitido[1]:%d/%m/%Y}")

    for cajita, fecha in ((cajitas[0], desde), (cajitas[1], hasta)):
        cerrar_ventanitas(pagina, tablero)    # por si quedó un calendario abierto
        cajita.fill(f"{fecha:%d/%m/%Y}")      # escribe sin hacer clic
        cajita.press("Enter")
        pagina.wait_for_timeout(1_500)
        cerrar_ventanitas(pagina, tablero)    # cierra el calendario que se abre
    pagina.wait_for_timeout(6_000)            # tiempo para que el tablero se actualice
    print(f"   fechas pedidas: {desde:%d/%m/%Y} a {hasta:%d/%m/%Y} "
          f"(el tablero muestra: {cajitas[0].input_value()} a {cajitas[1].input_value()})")
    foto.tomar("fechas_puestas")


def cerrar_ventanitas(pagina, tablero):
    """Cierra cualquier ventanita emergente (como el calendario) que quedó abierta.

    Power BI deja un "vidrio" transparente encima de todo mientras una
    ventanita está abierta (se llama cdk-overlay-backdrop). No se ve, pero no
    deja tocar nada. Lo quitamos probando, en orden:
      1. hacer clic en una esquina del vidrio (como hacer clic "afuera");
      2. presionar Escape;
      3. si sigue ahí, quitarlo a la fuerza (solo en el navegador del robot).
    """
    vidrio = tablero.locator(".cdk-overlay-backdrop")
    for intento in range(4):
        visibles = [v for v in vidrio.all() if v.is_visible()]
        if not visibles:
            return
        try:
            # Clic en la ESQUINA de arriba a la izquierda, nunca en el medio.
            # Lección de la segunda corrida real: un clic en el medio cayó sobre
            # una barra de la gráfica y filtró todo el tablero a un solo día.
            visibles[-1].click(timeout=3_000, force=True, position={"x": 3, "y": 3})
        except Exception:
            pass
        pagina.wait_for_timeout(700)
        pagina.keyboard.press("Escape")
        pagina.wait_for_timeout(700)
    # Último recurso: quitar el vidrio y las ventanitas a la fuerza.
    if any(v.is_visible() for v in vidrio.all()):
        print("   (quito a la fuerza una ventanita que no se quería cerrar)")
        vidrio.first.evaluate(
            "v => document.querySelectorAll('.cdk-overlay-backdrop, .cdk-overlay-pane')"
            ".forEach(e => e.remove())")
        pagina.wait_for_timeout(700)


def esconder_menu_del_bec(pagina):
    """Esconde el menú de arriba de la página del BEC.

    Ese menú se queda "flotando" y a veces tapa partes del tablero cuando
    el robot baja por la página. Lo escondemos solo en el navegador del
    robot; la página real no cambia.
    """
    try:
        pagina.add_style_tag(content="nav.navbar, .navbar__bar { display: none !important; }")
    except Exception:
        pass


def opcion_visible(tablero, texto):
    """La opción con ese texto que se VE en pantalla (o None).

    Puede haber varias opciones "Exportar datos" en la página (una por cada
    menú), pero solo la del menú abierto está a la vista.
    """
    for opcion in tablero.get_by_text(texto).all():
        try:
            if opcion.is_visible():
                return opcion
        except Exception:
            pass
    return None


def limpiar_seleccion(pagina, tablero):
    """Quita cualquier filtro por selección haciendo clic en un lugar vacío.

    En Power BI, si alguien hace clic en una barra de una gráfica, todo el
    tablero queda filtrado a esa barra. Un clic en un espacio vacío lo quita.
    """
    try:
        tablero.locator("body").click(position={"x": 4, "y": 4}, timeout=3_000)
    except Exception:
        pass
    pagina.wait_for_timeout(1_500)


BOTONES_MENU_CSS = ("button.vcMenuBtn, [data-testid='visual-more-options-btn'], "
                    "button[aria-label*='opciones' i], button[aria-label*='options' i]")

# Este pedacito corre DENTRO del navegador. Parte del encabezado de la tabla y
# va subiendo, "cajita por cajita", hasta la primera que tenga un botón «…».
# Esa cajita es la de la tabla, así que ese «…» es el de la tabla (y no el de
# la gráfica, que vive en otra cajita). Le pone una marca para encontrarlo.
MARCAR_MENU_DE_LA_TABLA = """(ancla, css) => {
    document.querySelectorAll('[data-robot]').forEach(e => e.removeAttribute('data-robot'));
    let caja = ancla.parentElement;
    while (caja && caja !== document.body) {
        const botones = caja.querySelectorAll(css);
        if (botones.length) {
            botones[botones.length - 1].setAttribute('data-robot', 'menu-tabla');
            caja.setAttribute('data-robot', 'caja-tabla');
            return true;
        }
        caja = caja.parentElement;
    }
    return false;
}"""


def cerrar_menu(pagina, tablero):
    """Cierra el menú «…» que quedó abierto (y el aviso de "Exportación correcta").

    Lección de la tercera corrida real: después de exportar, el menú de la
    gráfica se quedó abierto y el robot lo volvió a usar con los otros botones.
    """
    for _ in range(3):
        pagina.keyboard.press("Escape")
        pagina.wait_for_timeout(500)
        if opcion_visible(tablero, TEXTO_EXPORTAR_DATOS) is None:
            break
        limpiar_seleccion(pagina, tablero)       # clic en un lugar vacío
    cerrar_ventanitas(pagina, tablero)
    for equis in tablero.get_by_role("button", name=re.compile(r"cerrar|close", re.I)).all():
        try:
            if equis.is_visible():
                equis.click(timeout=1_500)
        except Exception:
            pass


def probar_menu(pagina, tablero, foto, nombre, ruta_temporal, revisar):
    """Si hay un menú abierto con "Exportar datos", exporta y revisa el archivo."""
    pagina.wait_for_timeout(1_200)
    if opcion_visible(tablero, TEXTO_EXPORTAR_DATOS) is None:
        foto.tomar(f"menu_sin_exportar_{nombre}")
        cerrar_menu(pagina, tablero)
        return False
    foto.tomar(f"menu_con_exportar_{nombre}")
    exportar(pagina, tablero, foto, ruta_temporal)
    try:
        revisar(ruta_temporal)
        print(f"   era la tabla correcta ({nombre})")
        return True
    except Exception as error:
        print(f"   {nombre}: no era la tabla ({error})")
        cerrar_menu(pagina, tablero)
        return False


def exportar_tabla(pagina, tablero, foto, ancla, ruta_temporal, revisar):
    """Encuentra el «…» de la tabla, exporta sus datos y revisa el archivo.

    Lecciones de las corridas reales en el tablero de energía:
      - la página tiene varios «…» (panel Filtros, gráfica, tabla). El de la
        gráfica también tiene "Exportar datos", pero exporta la gráfica;
      - el «…» de la tabla está escondido hasta que el mouse pasa por encima;
      - después de exportar, el menú se queda abierto: hay que cerrarlo.
    Por eso, cada archivo se REVISA y, si no es la tabla, se prueba otro camino.
    """
    cerrar_ventanitas(pagina, tablero)       # que nada tape la tabla
    limpiar_seleccion(pagina, tablero)       # que el tablero no quede filtrado
    titulo = tablero.get_by_text(ancla, exact=True).last
    titulo.wait_for(timeout=ESPERA_LARGA)
    for candidato in tablero.get_by_text(ancla, exact=True).all():
        if candidato.is_visible():
            titulo = candidato
    caja = titulo.bounding_box()

    def pasar_mouse():
        titulo.hover()
        pagina.wait_for_timeout(400)
        pagina.mouse.move(caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] + 25)
        pagina.wait_for_timeout(400)
        pagina.mouse.move(caja["x"] + caja["width"] - 5, caja["y"] + 3)
        pagina.wait_for_timeout(1_000)

    # --- Plan 1: el «…» que vive en la misma cajita que la tabla -----------
    pasar_mouse()
    foto.tomar("mouse_sobre_tabla")
    if titulo.evaluate(MARCAR_MENU_DE_LA_TABLA, BOTONES_MENU_CSS):
        print("   encontré el «…» que pertenece a la tabla")
        boton = tablero.locator("[data-robot='menu-tabla']")
        for forma in ("normal", "forzado", "por dentro"):
            pasar_mouse()
            try:
                if forma == "normal":
                    boton.click(timeout=ESPERA_CORTA)
                elif forma == "forzado":
                    boton.click(timeout=ESPERA_CORTA, force=True)
                else:
                    boton.evaluate("b => b.click()")
            except Exception:
                continue
            if probar_menu(pagina, tablero, foto, f"tabla_{forma}", ruta_temporal, revisar):
                return
    else:
        print("   no encontré un «…» dentro de la cajita de la tabla")

    # --- Plan 2: clic derecho sobre una fila de la tabla ------------------
    try:
        pagina.mouse.click(caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] + 25,
                           button="right")
        if probar_menu(pagina, tablero, foto, "clic_derecho", ruta_temporal, revisar):
            return
    except Exception:
        cerrar_menu(pagina, tablero)

    # --- Plan 3: probar los demás «…», del más cercano al más lejano ---------
    esquina = {"x": caja["x"] + caja["width"], "y": caja["y"] - 8}
    pasar_mouse()
    botones, vistos = [], set()
    for boton in tablero.locator(BOTONES_MENU_CSS).all() + \
            tablero.get_by_role("button", name=TEXTO_MAS_OPCIONES).all():
        caja_b = boton.bounding_box() if boton.is_visible() else None
        if caja_b:
            llave = (round(caja_b["x"]), round(caja_b["y"]))
            if llave not in vistos:          # el mismo botón puede salir dos veces
                vistos.add(llave)
                botones.append((boton, caja_b))
    botones.sort(key=lambda bc: (bc[1]["x"] - esquina["x"]) ** 2 + (bc[1]["y"] - esquina["y"]) ** 2)
    for intento, (boton, _) in enumerate(botones, start=1):
        cerrar_menu(pagina, tablero)
        pasar_mouse()
        try:
            boton.click(timeout=ESPERA_CORTA)
        except Exception:
            continue
        if probar_menu(pagina, tablero, foto, f"boton_{intento}", ruta_temporal, revisar):
            return
    raise RuntimeError("Probé todos los caminos y ninguno exportó la tabla correcta.")


def exportar(pagina, tablero, foto, ruta_temporal):
    """Hace clic en "Exportar datos" y luego en el botón "Exportar"."""
    opcion = opcion_visible(tablero, TEXTO_EXPORTAR_DATOS)
    if opcion is None:
        raise RuntimeError("No veo la opción «Exportar datos» en el menú.")
    opcion.click(timeout=ESPERA_CORTA)
    pagina.wait_for_timeout(2_000)
    foto.tomar("ventana_exportar")

    # "expect_download" significa: "prepárate, va a llegar un archivo".
    with pagina.expect_download(timeout=ESPERA_LARGA) as descarga:
        tablero.get_by_role("button", name=TEXTO_BOTON_EXPORTAR).last.click(timeout=ESPERA_CORTA)
    descarga.value.save_as(ruta_temporal)
    print(f"   archivo descargado: {descarga.value.suggested_filename}")


def revisar_primario(ruta):
    """Comprueba que el archivo del PRIMARIO sea el correcto ANTES de usarlo.

    Es como revisar que te dieron el pedido correcto antes de irte de la
    tienda: si algo no cuadra, no reemplazamos los datos buenos que ya
    teníamos.
    """
    tabla = leer_excel_bec(ruta)
    puntos = set(tabla["punto"].astype(str))
    if len(tabla) < 100:
        raise RuntimeError(f"El archivo tiene muy pocas filas ({len(tabla)}).")
    if puntos == {"Nacional"}:
        raise RuntimeError("El archivo es de la pestaña Nacional, no de Puntos.")
    print(f"   archivo revisado: {len(tabla)} filas, {len(puntos)} puntos, "
          f"meses de {tabla['mes'].min()} a {tabla['mes'].max()}")


def revisar_secundario(ruta):
    """Comprueba que el archivo del SECUNDARIO sea el correcto."""
    tabla = leer_excel_secundario(ruta)
    meses = tabla["mes"].nunique()
    if len(tabla) < 100:
        raise RuntimeError(f"El archivo tiene muy pocas filas ({len(tabla)}).")
    if meses < 6:
        raise RuntimeError(f"El archivo solo trae {meses} meses; parece que las fechas no se pusieron bien.")
    print(f"   archivo revisado: {len(tabla)} filas, {tabla['punto'].nunique()} puntos, "
          f"meses de {tabla['mes'].min()} a {tabla['mes'].max()}")


URL_BEC_ENERGIA = ("https://www.bmcbec.com.co/informaci%C3%B3n-operativa/"
                   "energ%C3%ADa-inyectada")


def revisar_energia(ruta):
    """Comprueba que el archivo de ENERGÍA INYECTADA sea el correcto."""
    from reporte_energia_inyectada import leer_energia
    tabla = leer_energia(ruta)
    if not {"punto", "fuente"} <= set(tabla.columns):
        raise RuntimeError("El archivo no trae las columnas de punto y fuente: no es la tabla.")
    if len(tabla) < 1000:
        raise RuntimeError(f"El archivo tiene muy pocas filas ({len(tabla)}).")
    if tabla["punto"].nunique() < 5:
        raise RuntimeError("El archivo trae muy pocos puntos; parece que quedó filtrado.")
    # Los datos deben llegar, como mínimo, hasta el último día del antepenúltimo
    # mes (hoy, 9 de diciembre: al menos hasta el 31 de octubre). Si llegan menos,
    # las fechas del tablero no quedaron bien y no reemplazamos los datos buenos.
    from datetime import timedelta
    inicio_mes = date.today().replace(day=1)
    limite = (inicio_mes - timedelta(days=1)).replace(day=1) - timedelta(days=1)
    if tabla["fecha"].max().date() < limite:
        raise RuntimeError(f"Los datos solo llegan hasta el {tabla['fecha'].max():%d/%m/%Y}: "
                           f"parece que las fechas del tablero no quedaron bien.")
    print(f"   archivo revisado: {len(tabla)} filas, {tabla['punto'].nunique()} puntos, "
          f"días del {tabla['fecha'].min():%d/%m/%Y} al {tabla['fecha'].max():%d/%m/%Y}")


# Las "fichas" de cada mercado: qué página abrir, qué hacer y dónde guardar.
hoy = date.today()
MERCADOS = [
    {"nombre": "primario", "url": config.URL_BEC_SUMINISTRO,
     "pestana_puntos": True, "fechas": None,
     "destino": os.path.join(config.CARPETA_DATOS, "puntos.xlsx"),
     "revisar": revisar_primario},
    {"nombre": "secundario", "url": config.URL_BEC_SECUNDARIO,
     "pestana_puntos": False,
     # Desde el 1 de enero de hace dos años hasta hoy (suficiente para
     # comparar con el año anterior y dibujar 13 meses).
     "fechas": (date(hoy.year - 2, 1, 1), hoy),
     "destino": os.path.join(config.CARPETA_DATOS, "secundario.xlsx"),
     "revisar": revisar_secundario},
    # Energía inyectada (información operativa). Solo se descarga si se pide
    # con --solo energia, así los otros reportes no cambian en nada.
    # Este tablero ya trae los últimos 12 meses: no hay que poner fechas.
    {"nombre": "energia", "url": URL_BEC_ENERGIA,
     "pestana_puntos": False, "solo_si_se_pide": True,
     # Lección de la primera corrida real: al robot el tablero le abrió con
     # un rango de solo 3 meses (dic-2025 a feb-2026), no con los últimos 12.
     # Por eso escribimos las fechas: desde el día 1 del mismo mes del año
     # pasado hasta hoy (el robot las ajusta al rango que permita el tablero).
     "fechas": (date(hoy.year - 1, hoy.month, 1), hoy),
     "ancla": "Energía (MBTU)",          # encabezado de la tabla (no tiene título)
     "destino": os.path.join(config.CARPETA_DATOS, "energia_inyectada.xlsx"),
     "revisar": revisar_energia},
]


def descargar_mercado(navegador, ficha):
    """Hace todos los pasos para UN mercado. Devuelve True si salió bien."""
    nombre = ficha["nombre"]
    temporal = f"descarga_{nombre}.xlsx"
    print(f"\n=== MERCADO {nombre.upper()} ===")
    contexto = navegador.new_context(locale="es-CO", accept_downloads=True,
                                     viewport={"width": 1600, "height": 1000})
    pagina = contexto.new_page()
    foto = Foto(pagina, nombre)
    try:
        print("1. Abriendo la página del BEC...")
        pagina.goto(ficha["url"], timeout=ESPERA_LARGA)
        esconder_menu_del_bec(pagina)
        foto.tomar("pagina_bec")

        print("2. Buscando el tablero de Power BI...")
        ancla = ficha.get("ancla", "Tabla de resultados")
        tablero = abrir_tablero(pagina, foto, ancla)

        if ficha["pestana_puntos"]:
            print("3. Entrando a la pestaña Puntos...")
            ir_a_pestana_puntos(pagina, tablero, foto)
        if ficha["fechas"]:
            print("3. Escribiendo el rango de fechas...")
            poner_fechas(pagina, tablero, foto, *ficha["fechas"])

        print("4. Buscando la tabla y exportando sus datos...")
        exportar_tabla(pagina, tablero, foto, ancla, temporal, ficha["revisar"])
    except Exception as error:
        foto.tomar("ERROR")
        print(f"EL ROBOT SE PERDIÓ en el mercado {nombre}: {error}")
        print("Revisa las fotos de la carpeta capturas/ para ver dónde.")
        return False
    finally:
        contexto.close()

    print("5. Revisando el archivo...")
    try:
        ficha["revisar"](temporal)
    except Exception as error:
        print(f"EL ARCHIVO NO SIRVE: {error} Conservo los datos anteriores.")
        return False
    os.makedirs(config.CARPETA_DATOS, exist_ok=True)
    shutil.move(temporal, ficha["destino"])
    print(f"¡Listo! Datos nuevos guardados en {ficha['destino']}")
    return True


def main():
    # Opción --solo: para el reporte semanal solo hace falta el secundario.
    #   python descargar_bec.py                    -> los dos mercados
    #   python descargar_bec.py --solo secundario  -> solo el secundario
    #   python descargar_bec.py --solo energia     -> solo la energía inyectada
    lector = argparse.ArgumentParser(description="Robot que descarga datos del BEC")
    lector.add_argument("--solo", choices=[f["nombre"] for f in MERCADOS],
                        help="descargar solo este mercado")
    opciones = lector.parse_args()
    if opciones.solo:
        fichas = [f for f in MERCADOS if f["nombre"] == opciones.solo]
    else:
        fichas = [f for f in MERCADOS if not f.get("solo_si_se_pide")]

    print("ROBOT: voy por los datos al BEC...")
    estado = {}
    with sync_playwright() as p:
        navegador = p.chromium.launch()
        for ficha in fichas:
            salio_bien = descargar_mercado(navegador, ficha)
            estado[ficha["nombre"]] = "ok" if salio_bien else "fallo"
        navegador.close()

    # La notita para el reporte.
    with open(ARCHIVO_ESTADO, "w", encoding="utf-8") as archivo:
        json.dump(estado, archivo)
    print(f"\nRESUMEN: {estado}")
    if "fallo" in estado.values():
        sys.exit(1)        # avisa a GitHub que algo falló (el reporte sale igual)


if __name__ == "__main__":
    main()
