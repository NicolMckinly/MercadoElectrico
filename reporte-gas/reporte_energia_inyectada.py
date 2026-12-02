# =====================================================================
# reporte_energia_inyectada.py  —  INFORME MENSUAL DE ENERGÍA INYECTADA
# ---------------------------------------------------------------------
# Los otros informes miran lo que se NEGOCIA (contratos). Este mira lo que
# FLUYE de verdad: cuánto gas entró físicamente al Sistema Nacional de
# Transporte (SNT) cada día, por punto de entrada.
#
# Es como la diferencia entre las reservas de un restaurante (contratos) y
# los platos que de verdad salieron de la cocina (energía inyectada).
#
# El BEC publica esta información en los primeros 5 días hábiles de cada
# mes. Por eso el informe se pide cada día del 1 al 10, y:
#   - si el BEC todavía no publicó el mes anterior completo, no hace nada;
#   - si ya lo publicó, arma el informe y lo envía.
#
# Formas de ejecutarlo:
#   python reporte_energia_inyectada.py                  -> el mes pasado
#   python reporte_energia_inyectada.py --mes 2026-10    -> un mes específico
#   python reporte_energia_inyectada.py --enviar         -> además lo envía
#   python reporte_energia_inyectada.py --ya-enviado     -> solo responde si el
#        archivo guardado ya trae el mes completo (o sea, si ya se envió)
#
# Reutiliza piezas de generar_reporte.py; no cambia ningún otro informe.
# =====================================================================

import argparse
import os
import sys
from datetime import date

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config
import enviar_correo
from generar_reporte import (
    CELDA, MES_LARGO, NOMBRE_MES, TITULO_COL, armar_html, cambio_pct, estilo_basico,
    figura_a_png, flecha, fmt_num, h1_mercado, h2, h3, imagen, lista, mes_bonito,
    parrafo_gris, png_a_texto, sin_tildes, texto_cambio,
)

ARCHIVO = os.path.join(config.CARPETA_DATOS, "energia_inyectada.xlsx")
MESES_HISTORIA = 12

# Colores solo para este informe (validados para daltonismo). Se usan en
# gráficas separadas por punto, así que el color nunca es lo único que dice
# qué punto es.
# Puntos de ESTE informe. Son distintos a los de los otros informes
# (config.PUNTOS_SEGUIMIENTO): aquí no va Mamonal, que es un punto de entrega
# y no aparece en la energía inyectada, y sí va Cupiagua.
# A la izquierda, el nombre en el informe; a la derecha, palabras clave.
PUNTOS = {
    "Cusiana": ["cusiana"],
    "Cupiagua": ["cupiagua"],          # incluye "PK8 CUPIAGUA" (siempre en 0)
    "Floreña": ["florena"],
    "Cartagena (GNL importado)": ["spec", "fsru"],
}
COLORES = {"Cusiana": "#2F6BD8", "Cupiagua": "#0E9F8E", "Floreña": "#C2410C",
           "Cartagena (GNL importado)": "#7C3AED"}
COLOR_NACIONAL, COLOR_IMPORTADO = "#2F6BD8", "#E8590C"

# Si el promedio diario de un punto se aleja más de este porcentaje de su
# promedio de 12 meses, sale como alerta.
ALERTA_PCT = 15
# Un día con menos de esta fracción del promedio del mes cuenta como "caída"
# (por ejemplo, un mantenimiento).
UMBRAL_CAIDA = 0.5


# =====================================================================
# PASO 1. Leer el archivo del BEC
# =====================================================================

def leer_energia(ruta):
    """Lee la tabla de energía inyectada del BEC y la deja limpia.

    Columnas que salen: fecha, tipo (NACIONAL / IMPORTADO), punto, fuente
    (el campo) y energia (MBTU de ese día, o sea MBTUD).
    """
    crudo = pd.read_excel(ruta, header=None)
    fila = next(i for i, r in crudo.iterrows() if str(r.iloc[0]).strip().startswith("Fecha"))
    tabla = crudo.iloc[fila + 1:].copy()
    nombres = {}
    for i, col in enumerate(crudo.iloc[fila]):
        texto = sin_tildes(col)
        if texto.startswith("fecha"):
            nombres[i] = "fecha"
        elif "tipo" in texto:
            nombres[i] = "tipo"
        elif "punto" in texto:
            nombres[i] = "punto"
        elif "fuente" in texto:
            nombres[i] = "fuente"
        elif "energia" in texto or "cantidad" in texto:
            nombres[i] = "energia"
    tabla = tabla[list(nombres)].rename(columns=nombres)
    # La última fila del Excel trae el texto "Filtros aplicados": no es una fecha.
    tabla["fecha"] = pd.to_datetime(tabla["fecha"], errors="coerce", dayfirst=True)
    tabla = tabla[tabla["fecha"].notna()].copy()
    tabla["energia"] = pd.to_numeric(tabla["energia"], errors="coerce").fillna(0)
    tabla["mes"] = tabla["fecha"].dt.to_period("M")
    return tabla


def mes_completo(tabla, mes):
    """¿El archivo ya trae TODOS los días de ese mes? (¿ya lo publicó el BEC?)"""
    return tabla["fecha"].max().normalize() >= mes.end_time.normalize()


def puntos_de_inyeccion(tabla):
    """Reparte las filas en los puntos que seguimos (Cusiana, Floreña, SPEC...).

    Devuelve los puntos que SÍ existen en la energía inyectada y la lista de
    los que no (por si el BEC algún día deja de publicar alguno).
    """
    grupos, ausentes = {}, []
    for nombre, palabras in PUNTOS.items():
        filas = tabla[tabla["punto"].astype(str).apply(
            lambda p: any(sin_tildes(k) in sin_tildes(p) for k in palabras))]
        if len(filas):
            grupos[nombre] = filas
        else:
            ausentes.append(nombre)
    return grupos, ausentes


# =====================================================================
# PASO 2. Calcular
# =====================================================================

def diario(tabla):
    """Energía de cada día (sumando todas las fuentes del punto)."""
    return tabla.groupby(tabla["fecha"].dt.normalize())["energia"].sum()


def promedio_mensual(tabla):
    """Promedio diario de cada mes (MBTUD)."""
    d = diario(tabla)
    return d.groupby(d.index.to_period("M")).mean()


def resumen_punto(tabla, total_pais_mes, mes):
    """Los números clave de un punto en el mes."""
    d = diario(tabla)
    del_mes = d[d.index.to_period("M") == mes]
    prom = promedio_mensual(tabla)
    previos = prom[prom.index < mes].tail(MESES_HISTORIA)
    r = {
        "promedio": del_mes.mean(),
        "total": del_mes.sum(),
        "maximo": del_mes.max(), "dia_max": del_mes.idxmax(),
        "minimo": del_mes.min(), "dia_min": del_mes.idxmin(),
        "anterior": prom.get(mes - 1, float("nan")),
        "prom_12": previos.mean() if len(previos) else float("nan"),
        "participacion": 100 * del_mes.sum() / total_pais_mes if total_pais_mes else float("nan"),
        "caidas": [dia for dia, v in del_mes.items() if v < UMBRAL_CAIDA * del_mes.mean()],
        "fuentes": (tabla[tabla["mes"] == mes].groupby("fuente")["energia"].sum()
                    .sort_values(ascending=False)),
    }
    return r


def fmt_dia(dia):
    return f"{dia.day} de {MES_LARGO[dia.month]}"


def frases_punto(nombre, r, mes):
    frases = [f"En {mes_bonito(mes)} inyectó en promedio {fmt_num(r['promedio'])} MBTUD "
              f"({fmt_num(r['total'])} MBTU en el mes), el "
              f"{str(round(r['participacion'], 1)).replace('.', ',')} % de todo el gas que entró al SNT."]
    frases.append(f"Frente a {mes_bonito(mes - 1)}, el promedio diario "
                  f"{texto_cambio(cambio_pct(r['promedio'], r['anterior']))}; frente a su "
                  f"promedio de los últimos 12 meses ({fmt_num(r['prom_12'])} MBTUD), "
                  f"{texto_cambio(cambio_pct(r['promedio'], r['prom_12']))}.")
    frases.append(f"El día de más inyección fue el {fmt_dia(r['dia_max'])} "
                  f"({fmt_num(r['maximo'])} MBTUD) y el de menos, el {fmt_dia(r['dia_min'])} "
                  f"({fmt_num(r['minimo'])} MBTUD).")
    if r["caidas"]:
        dias = ", ".join(str(d.day) for d in r["caidas"])
        frases.append(f"Hubo caídas fuertes (menos de la mitad del promedio) los días {dias} "
                      f"de {MES_LARGO[mes.month]}: puede ser un mantenimiento o una falla.")
    if len(r["fuentes"]) > 1 or (len(r["fuentes"]) == 1 and r["fuentes"].index[0].upper() != nombre.upper()):
        fuentes = "; ".join(f"{f}: {fmt_num(v / mes.days_in_month)} MBTUD"
                            for f, v in r["fuentes"].items() if v > 0)
        frases.append(f"Origen del gas: {fuentes}.")
    return frases


# =====================================================================
# PASO 3. Gráficas
# =====================================================================

def grafica_dias(grupos, mes):
    """Una gráfica pequeña por punto: la inyección de cada día del mes.

    Van separadas porque las escalas son muy distintas (Floreña inyecta
    unas 25 veces menos que Cusiana): en una sola gráfica Floreña sería
    una raya pegada al piso. La línea punteada es el promedio del mes.
    """
    dias = pd.date_range(mes.start_time, mes.end_time.normalize(), freq="D")
    fig, ejes = plt.subplots(len(grupos), 1, figsize=(10, 2.3 * len(grupos)), sharex=True)
    ejes = ejes if len(grupos) > 1 else [ejes]
    for ax, (nombre, tabla) in zip(ejes, grupos.items()):
        serie = diario(tabla).reindex(dias)
        color = COLORES.get(nombre, "#6B7280")
        ax.plot(range(len(dias)), serie.values / 1000, color=color, linewidth=2,
                marker="o", markersize=3.5)
        ax.axhline(serie.mean() / 1000, color=color, linewidth=1, linestyle=":", alpha=0.8)
        ax.set_title(nombre, loc="left", fontsize=10, fontweight="bold", color="#111827")
        ax.set_ylabel("GBTUD", fontsize=8)
        estilo_basico(ax)
    ejes[-1].set_xticks(range(0, len(dias), 2))
    ejes[-1].set_xticklabels([str(d.day) for d in dias[::2]], fontsize=8)
    ejes[-1].set_xlabel(f"Días de {MES_LARGO[mes.month]}", fontsize=8)
    fig.tight_layout()
    return figura_a_png(fig)


def grafica_meses(grupos, meses):
    """Una gráfica pequeña por punto: promedio diario de cada uno de los 12 meses."""
    fig, ejes = plt.subplots(len(grupos), 1, figsize=(10, 2.3 * len(grupos)), sharex=True)
    ejes = ejes if len(grupos) > 1 else [ejes]
    for ax, (nombre, tabla) in zip(ejes, grupos.items()):
        serie = promedio_mensual(tabla).reindex(meses) / 1000
        color = COLORES.get(nombre, "#6B7280")
        barras = ax.bar(range(len(meses)), serie.values, color=color, width=0.7)
        barras[-1].set_edgecolor("#111827")
        barras[-1].set_linewidth(1.5)
        ultimo = serie.iloc[-1]
        if pd.notna(ultimo):
            ax.annotate(f"{ultimo:.1f}".replace(".", ","), (len(meses) - 1, ultimo),
                        textcoords="offset points", xytext=(0, 3), ha="center",
                        fontsize=8, color="#111827", fontweight="bold")
        ax.set_title(nombre, loc="left", fontsize=10, fontweight="bold", color="#111827")
        ax.set_ylabel("GBTUD", fontsize=8)
        estilo_basico(ax)
    ejes[-1].set_xticks(range(len(meses)))
    ejes[-1].set_xticklabels([f"{NOMBRE_MES[m.month]}\n{m.year}" for m in meses], fontsize=8)
    fig.tight_layout()
    return figura_a_png(fig)


def grafica_pais(tabla, meses):
    """Todo el país: gas nacional e importado, promedio diario de cada mes."""
    fig, ax = plt.subplots(figsize=(10, 3.6))
    base = [0.0] * len(meses)
    for tipo, color, etiqueta in (("NACIONAL", COLOR_NACIONAL, "Nacional"),
                                  ("IMPORTADO", COLOR_IMPORTADO, "Importado")):
        serie = promedio_mensual(tabla[tabla["tipo"].astype(str).str.upper() == tipo]) \
            .reindex(meses).fillna(0) / 1000
        ax.bar(range(len(meses)), serie.values, bottom=base, color=color, width=0.7,
               label=etiqueta, edgecolor="#FFFFFF", linewidth=1)
        base = [b + v for b, v in zip(base, serie.values)]
    ax.set_xticks(range(len(meses)))
    ax.set_xticklabels([f"{NOMBRE_MES[m.month]}\n{m.year}" for m in meses], fontsize=8)
    ax.set_ylabel("GBTUD")
    estilo_basico(ax)
    ax.legend(fontsize=8, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.18), frameon=False)
    return figura_a_png(fig)


# =====================================================================
# PASO 4. Cuadro resumen y armado del informe
# =====================================================================

def cuadro_html(resumenes, ausentes, total, mes):
    """Cuadro con el mismo estilo del informe de periodo."""
    azul = "#13306B"
    th = (f"padding:8px 10px;color:#FFFFFF;font-weight:700;text-align:center;"
          f"border:1px solid #2E5AA3;background:{azul};font-size:13px")
    td = "padding:9px 10px;border:1px solid #DDE3EC;text-align:center;font-size:14px"
    filas = ""
    for nombre, r in resumenes.items():
        filas += (f"<tr><td style='{td};text-align:left;font-weight:700;color:{azul}'>{nombre}</td>"
                  f"<td style='{td}'>{fmt_num(r['promedio'])}</td>"
                  f"<td style='{td}'>{flecha(cambio_pct(r['promedio'], r['anterior']))}</td>"
                  f"<td style='{td}'>{flecha(cambio_pct(r['promedio'], r['prom_12']))}</td>"
                  f"<td style='{td}'>{fmt_num(r['minimo'])} – {fmt_num(r['maximo'])}</td>"
                  f"<td style='{td}'>{str(round(r['participacion'], 1)).replace('.', ',')} %</td></tr>")
    for nombre in ausentes:
        filas += (f"<tr><td style='{td};text-align:left;font-weight:700;color:{azul}'>{nombre}</td>"
                  f"<td style='{td};color:#6B7280;font-size:13px' colspan='5'>Sin datos de "
                  f"inyección en el BEC</td></tr>")
    filas += (f"<tr><td style='{td};text-align:left;font-weight:700'>Total país</td>"
              f"<td style='{td};font-weight:700'>{fmt_num(total['promedio'])}</td>"
              f"<td style='{td}'>{flecha(cambio_pct(total['promedio'], total['anterior']))}</td>"
              f"<td style='{td}'>{flecha(cambio_pct(total['promedio'], total['prom_12']))}</td>"
              f"<td style='{td}'>{fmt_num(total['minimo'])} – {fmt_num(total['maximo'])}</td>"
              f"<td style='{td}'>100 %</td></tr>")
    titulo = f"Energía inyectada al SNT: {MES_LARGO[mes.month]} de {mes.year}".upper()
    return f"""
<div style="margin:6px 0 28px;border:1px solid #DDE3EC;border-radius:8px;overflow:hidden">
  <div style="background:#EAF2FB;padding:14px 18px">
    <div style="font-family:Arial,Helvetica,sans-serif;font-size:21px;font-weight:800;color:{azul}">{titulo}</div>
    <div style="font-size:14px;color:#1F4A8F;margin-top:2px">Gas que entró físicamente al sistema, por punto de entrada</div>
  </div>
  <div style="overflow-x:auto">
  <table style="width:100%;border-collapse:collapse">
    <tr><th style="{th};text-align:left">Punto</th><th style="{th}">Promedio diario<br>(MBTUD)</th>
        <th style="{th}">vs. mes<br>anterior</th><th style="{th}">vs. promedio<br>12 meses</th>
        <th style="{th}">Día mín. – máx.<br>(MBTUD)</th><th style="{th}">% del total<br>del país</th></tr>
    {filas}
  </table>
  </div>
  <p style="margin:0;padding:8px 12px;font-size:12px;color:#374151;background:#FFFFFF">
  <b>Nota:</b> MBTUD = millones de BTU por día. ▲ rojo = subió, ▼ verde = bajó (las flechas solo
  indican la dirección del cambio, no si es bueno o malo).</p>
</div>"""


def main():
    lector = argparse.ArgumentParser(description="Informe mensual de energía inyectada")
    lector.add_argument("--mes", help="mes a reportar (AAAA-MM). Si no lo pones, el mes pasado.")
    lector.add_argument("--enviar", action="store_true", help="envía el informe por Gmail")
    lector.add_argument("--ya-enviado", action="store_true",
                        help="solo revisa si el archivo guardado ya trae el mes completo")
    opciones = lector.parse_args()
    hoy = date.today()
    mes = pd.Period(opciones.mes, freq="M") if opciones.mes else pd.Period(hoy, freq="M") - 1

    # Modo "¿ya se envió?": el archivo de datos guardado en GitHub sirve de señal.
    # Si ya trae el mes completo, quiere decir que el informe de ese mes ya salió.
    if opciones.ya_enviado:
        ya = os.path.exists(ARCHIVO) and mes_completo(leer_energia(ARCHIVO), mes)
        print(f"¿El informe de {mes_bonito(mes)} ya se envió? {'sí' if ya else 'no'}")
        sys.exit(0 if ya else 1)

    print(f"Informe de energía inyectada: {mes_bonito(mes)}")
    tabla = leer_energia(ARCHIVO)
    ultimo = tabla["fecha"].max()
    if not mes_completo(tabla, mes):
        print(f"El BEC todavía no ha publicado {mes_bonito(mes)} completo (los datos llegan "
              f"hasta el {ultimo:%d/%m/%Y}). No hago nada; vuelvo a revisar otro día.")
        return

    meses = list(pd.period_range(end=mes, periods=MESES_HISTORIA, freq="M"))
    grupos, ausentes = puntos_de_inyeccion(tabla)
    # El BEC también incluye gas de campos aislados que NO entra al SNT
    # (aparece como punto "No Inyectado al SNT"). Lo separamos del total.
    no_snt = tabla["punto"].astype(str).str.contains("No Inyectado", case=False)
    tabla_aislados, tabla = tabla[no_snt], tabla[~no_snt]
    total_pais_mes = tabla[tabla["mes"] == mes]["energia"].sum()
    resumenes = {n: resumen_punto(t, total_pais_mes, mes) for n, t in grupos.items()}
    total = resumen_punto(tabla, total_pais_mes, mes)

    # Alertas: puntos que se alejan de lo normal, y días de caída fuerte.
    alertas = []
    for nombre, r in resumenes.items():
        pct = cambio_pct(r["promedio"], r["prom_12"])
        if pct is not None and abs(pct) > ALERTA_PCT:
            palabra = "más" if pct > 0 else "menos"
            alertas.append(f"{nombre}: inyectó {abs(pct):.0f} % {palabra} que su promedio de 12 meses.")
        if r["caidas"]:
            alertas.append(f"{nombre}: {len(r['caidas'])} día(s) con caída fuerte de inyección.")

    # Nacional vs. importado en todo el país.
    del_mes = tabla[tabla["mes"] == mes]
    importado = del_mes[del_mes["tipo"].astype(str).str.upper() == "IMPORTADO"]["energia"].sum()
    pct_imp = 100 * importado / total_pais_mes if total_pais_mes else 0
    prom = tabla.groupby(["mes", tabla["tipo"].astype(str).str.upper()])["energia"].sum().unstack(fill_value=0)
    pct_imp_ant = (100 * prom.loc[mes - 1].get("IMPORTADO", 0) / prom.loc[mes - 1].sum()
                   if (mes - 1) in prom.index else None)
    frases_pais = [f"En {mes_bonito(mes)} entraron al SNT en promedio {fmt_num(total['promedio'])} "
                   f"MBTUD; el {pct_imp:.0f} % fue gas importado"
                   + (f" (el mes anterior fue el {pct_imp_ant:.0f} %)." if pct_imp_ant is not None else ".")]
    aislados_mes = tabla_aislados[tabla_aislados["mes"] == mes]["energia"].sum()
    if aislados_mes:
        frases_pais.append(f"Aparte, los campos aislados que no entran al SNT produjeron en promedio "
                           f"{fmt_num(aislados_mes / mes.days_in_month)} MBTUD (no se cuentan en el total).")

    imagenes = {"ei_dias": grafica_dias(grupos, mes),
                "ei_meses": grafica_meses(grupos, meses),
                "ei_pais": grafica_pais(tabla, meses)}

    def cuerpo(src):
        partes = [cuadro_html(resumenes, ausentes, total, mes),
                  h1_mercado("Todo el país"), lista(frases_pais),
                  h3("Gas nacional e importado, promedio diario de cada mes"),
                  imagen(src("ei_pais"), "Nacional e importado"),
                  h1_mercado("Puntos que seguimos"),
                  h3(f"Día por día en {MES_LARGO[mes.month]}"),
                  parrafo_gris("Una gráfica por punto, porque sus tamaños son muy distintos. "
                               "La línea punteada es el promedio del mes."),
                  imagen(src("ei_dias"), "Día por día"),
                  h3("Últimos 12 meses"),
                  parrafo_gris("Promedio diario de cada mes. La barra con borde negro es el mes "
                               "de este informe."),
                  imagen(src("ei_meses"), "Últimos 12 meses")]
        for nombre, r in resumenes.items():
            partes += [h2(nombre), lista(frases_punto(nombre, r, mes))]
        return "".join(partes)

    pie = (f"<p style='margin:0'>Archivo leído: energia_inyectada.xlsx, con datos del "
           f"{tabla['fecha'].min():%d/%m/%Y} al {ultimo:%d/%m/%Y}.</p>")
    piezas = dict(titulo=f"Energía inyectada al SNT: {mes_bonito(mes)}",
                  subtitulo=(f"Informe mensual · Información operativa · "
                             f"{' · '.join(PUNTOS)} · corte al {hoy:%d/%m/%Y}"),
                  avisos=[], alertas=alertas, pie=pie, prueba=False,
                  fuente=("Fuente: Gestor del Mercado de Gas Natural (BMC), información operativa "
                          "publicada en el BEC (Energía Inyectada SNT y cantidades de campos "
                          "aislados). Muestra el gas que entró físicamente al sistema, no lo "
                          "contratado."))
    os.makedirs(config.CARPETA_SALIDA, exist_ok=True)
    ruta = os.path.join(config.CARPETA_SALIDA, f"energia_inyectada_{mes}.html")
    with open(ruta, "w", encoding="utf-8") as archivo:
        archivo.write(armar_html(**piezas, cuerpo=cuerpo(lambda n: png_a_texto(imagenes[n]))))
    print(f"Informe guardado en: {ruta}")

    if opciones.enviar:
        acceso = enviar_correo.datos_de_acceso()
        if acceso is None:
            raise SystemExit("No encontré GMAIL_USUARIO, GMAIL_CLAVE_APP o CORREO_DESTINO.")
        usuario, clave, destino = acceso
        asunto = f"Energía inyectada al SNT: {mes_bonito(mes)}"
        if alertas:
            asunto += f" ({len(alertas)} alerta{'s' if len(alertas) > 1 else ''})"
        correo = enviar_correo.armar_correo(asunto, armar_html(**piezas, cuerpo=cuerpo(lambda n: f"cid:{n}")),
                                            imagenes, remitente=usuario, destino=destino, adjunto=ruta)
        enviar_correo.enviar(correo, usuario, clave)
        print(f"Correo enviado a: {destino}")
        # Le avisamos a GitHub que sí se envió (para guardar el archivo de datos).
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as salida:
                salida.write("enviado=si\n")


if __name__ == "__main__":
    main()
