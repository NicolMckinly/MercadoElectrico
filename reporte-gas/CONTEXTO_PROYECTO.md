## Objetivo

Hacer seguimiento al mercado de gas natural de Colombia, por **punto de
entrega**: **Cusiana, Floreña y Cartagena (GNL importado)**. (Antes era por
región Orinoquía; el usuario decidió cambiarlo a puntos.) Un reporte que se genere solo y llegue por correo el
**último día hábil de cada mes**, con gráficas y un análisis breve sobre:
cantidades contratadas, precios, modalidades de contrato, mercado primario y
secundario, puntos de entrega y campo de origen.

## Fuente de los datos

- **BEC** (Boletín Electrónico Central) del **Gestor del Mercado de Gas
  Natural**, función que ejerce la Bolsa Mercantil de Colombia (BMC).
  Página del mercado primario:
  https://www.bmcbec.com.co/informaci%C3%B3n-transaccional/mercado-primario/informaci%C3%B3n-suministro
- Los datos salen del **registro obligatorio de contratos**: vendedores y
  compradores declaran sus contratos ante el Gestor. Norma vigente:
  **Resolución CREG 102 015 de 2025** (derogó la CREG 186 de 2020; eliminó
  las modalidades C1 y C2).
- El tablero es **Power BI**. Pestañas "Nacional" y "Puntos". Tiene una
  "Tabla de resultados" que se exporta con "…" → "Exportar datos".
- Unidades: cantidad en **MBTUD**; precio en **USD/MBTU**.

### Limitaciones importantes de los datos

- El Gestor **no publica negociaciones individuales con nombres**: no se
  puede saber, con datos públicos, quién compró a quién. Los vendedores se
  pueden inferir por campo; los compradores en general no.
  Opción: preguntar a la BMC por servicios de información
  (gestordegas@bolsamercantil.com.co).
- Con la norma de 2025, las ofertas de negociación directa del mercado
  primario deben publicarse en la web del vendedor y anunciarse vía el
  Gestor (fuente posible para saber quién ofrece y de qué campo).
- Las cantidades del archivo exportado **coinciden exactamente** con el
  tablero. Los **precios difieren unos centavos**: el BEC probablemente
  pondera también por duración del contrato, dato que no viene en el
  archivo. Nuestro precio es ponderado solo por cantidad.
- "ND" = precio no disponible.

## Dónde vive el proyecto

Repositorio público **NicolMckinly/MercadoElectrico** (rama `master`), que ya
tiene otro sistema (API, Correos, BaseDatos, etc.). El proyecto de gas está en
la carpeta **`reporte-gas/`**. El despertador está en la raíz:
`.github/workflows/reporte_gas_mensual.yml`, con
`working-directory: reporte-gas`, una cajita `mes` en "Run workflow", y los
secretos del usuario: `CORREO_REMITENTE` → GMAIL_USUARIO,
`CORREO_CONTRASENA_APP` → GMAIL_CLAVE_APP, `CORREO_DESTINO_GAS` → CORREO_DESTINO.
Nunca subir archivos a la raíz del repositorio (pisaría el otro sistema).

## Estado actual del proyecto

| Etapa | Estado |
|---|---|
| 1. Reporte mensual con gráficas y análisis automático | Hecho |
| 2. Envío por Gmail | Hecho (probado con simulador; falta la prueba real) |
| 3. Despertador de GitHub Actions (último día hábil) | Hecho (falta subirlo y probarlo) |
| 4. Descarga automática de datos del BEC (robot Playwright) | Hecho (probado contra un tablero falso; falta la prueba real) |

## Estructura del proyecto

| Archivo | Qué hace |
|---|---|
| `generar_reporte.py` | Programa principal: lee el Excel, calcula, grafica, arma el HTML y (opcional) envía. |
| `config.py` | Panel de control: ruta del Excel, `PUNTOS_SEGUIMIENTO` (nombre en el reporte → palabras clave, sin importar tildes ni mayúsculas), umbrales de alerta, colores. |
| `calendario.py` | Calcula el último día hábil del mes con festivos de Colombia (librería `holidays`). |
| `descargar_bec.py` | Robot (Playwright, Chromium invisible, locale es-CO): abre `config.URL_BEC_SUMINISTRO`, busca el iframe cuyo src contiene "powerbi" y lo abre directo, clic en la pestaña "Puntos" (texto exacto), hover sobre "Tabla de resultados", botón «…» (prueba varios selectores: rol button "Más opciones/More options", `data-testid=visual-more-options-btn`, `.vcMenuBtn`, aria-label), "Exportar datos", botón "Exportar" y espera la descarga. Toma fotos numeradas en `capturas/`. Revisa el archivo (≥100 filas y que no sea solo "Nacional") antes de reemplazar `datos/puntos.xlsx`; si falla, conserva el anterior y sale con código 1. |
| `enviar_correo.py` | Envía por Gmail (SMTP SSL, smtp.gmail.com:465) con imágenes como CID y el HTML adjunto. |
| `.github/workflows/reporte_mensual.yml` | Corre los días 24–31 a las 15:00 UTC (10 a.m. Colombia, `TZ: America/Bogota`); el script decide si es el último día hábil. Tiene botón manual. |
| `requirements.txt` | pandas, openpyxl, matplotlib, holidays, playwright. |
| `pruebas/` | `crear_datos_prueba.py` genera `ficticio_<punto>.xlsx` (un archivo por punto) con datos INVENTADOS en formato BEC. `--prueba` los usa y el reporte muestra un aviso grande. |
| `datos/` | Carpeta con los Excel exportados del BEC (a mano por ahora). El programa lee y junta TODOS los .xlsx (`config.CARPETA_DATOS`). El tablero del BEC solo deja elegir un punto a la vez, así que se descargan 3 archivos: `cusiana.xlsx`, `florena.xlsx`, `cartagena.xlsx`. Si un archivo no trae la columna de punto, se usa su nombre. Archivos idénticos se leen una sola vez (huella MD5). |
| `salida/` | Reportes generados (ignorada por git). |

### Opciones del programa

- `python generar_reporte.py` → reporte del mes actual.
- `python generar_reporte.py --mes 2026-09` → un mes específico.
- `python generar_reporte.py --solo-ultimo-dia-habil` → solo trabaja el último día hábil.
- `python generar_reporte.py --enviar` → además envía por Gmail.
- `python generar_reporte.py --prueba` → usa los datos inventados de `pruebas/`.

### Secretos de GitHub que usa el workflow

`GMAIL_USUARIO`, `GMAIL_CLAVE_APP` (contraseña de aplicación de 16 letras,
requiere verificación en dos pasos) y `CORREO_DESTINO` (uno o varios,
separados por coma). Si el secreto del usuario tiene otro nombre, se cambia
solo el lado derecho en el YAML (`${{ secrets.NOMBRE }}`).

### Qué contiene el reporte

1. Aviso si el archivo solo trae "Nacional" o si no encontró algún punto.
2. Caja de alertas por punto (precio > 20 % sobre su promedio de 12 meses,
   o cantidad > 1,5 veces su promedio).
3. Comparación entre puntos: frases (participación, punto más caro y más
   barato, diferencia), tabla con flechas de cambio frente al mes anterior,
   gráfica de precio por punto, gráfica de cantidad por punto y gráfica de
   dispersión de cada negociación del mes (color = modalidad).
4. Una sección por punto: frases (cantidad, cambios contra el mes anterior,
   el año anterior y su promedio; modalidad principal; rango de precios),
   tabla por modalidad y gráfica de barras apiladas + línea de precio.
5. Al final: qué nombres del BEC cayeron en cada punto y qué otros puntos
   había en el archivo (para ajustar las palabras clave).
6. Si el archivo solo trae "Nacional", el reporte funciona igual con una
   sola sección "Nacional".

## Hallazgos sobre los nombres de los puntos en el BEC

- El BEC cambió los nombres en 2025: `CUSIANA` → `PLANTA CUSIANA`;
  `FLOREÑA` → `PLANTA FLOREÑA`; `Unidad Flotante de Almacenamiento y
  Regasificación (FSRU)` (nov-2024 a ago-2025) → `SPEC` (desde ago-2025).
  Las palabras clave unen ambos nombres para tener la historia completa.
- Palabras clave actuales: Cusiana `["cusiana"]`, Floreña `["florena"]`,
  Cartagena (GNL importado) `["spec", "fsru"]`.
- NO se usa "cartagena": el punto `CARTAGENA` del BEC existe desde 2015, con
  modalidades y precios variados (no es solo gas importado). También existe
  `CARTAGENA CONEXIÓN` (1 fila, 2019). Pendiente: preguntar al usuario si
  quiere seguir `CARTAGENA` como punto aparte.
- `SPEC_CGI` no aparece en los contratos (solo en información operativa).
- El gas importado (SPEC) se negocia más o menos cada 3 meses (ago-2025,
  nov-2025, feb-2026, may-2026, ago-2026), siempre "Firme al 95%". Por eso,
  si el mes anterior no tuvo negocios, el reporte compara con la última
  negociación. Floreña tiene volúmenes muy pequeños desde nov-2025.
- Otros puntos cercanos que el usuario podría querer después: `CUPIAGUA`,
  `PLANTA CUPIAGUA`, `Cupiagua Sur`, `PK8 CUPIAGUA`, `APIAY`.
- Otra fuente posible (información operativa): "Energía Inyectada" diaria por
  punto (Nacional vs Importado), en MBTUD. No trae precios ni modalidades.

## Mercado secundario (agregado el 28/10/2026)

- Página: Información Transaccional → Mercado Secundario → Información de
  Suministro (`config.URL_BEC_SECUNDARIO`). Tablero con una sola pestaña
  ("Sum Sec"), sin pestaña "Puntos". Trae por defecto un rango de fechas de
  solo un año (01/01/2025–31/12/2025): el robot escribe el rango (1 de enero
  de hace dos años → hoy) en las dos cajitas de fecha antes de exportar.
- Tabla de resultados DIARIA: Fecha*, Punto de Estándar de Entrega, Centro
  Poblado, Modalidad Contractual, Cantidad (MBTUD), Precio mínimo, Precio
  promedio ponderado, Precio máximo, Precio promedio intermediación,
  Número de Negociaciones. `leer_excel_secundario` la convierte a las
  mismas columnas del primario (mes, punto, modalidad, cantidad, precio) +
  precio_min, precio_max, intermediacion, negociaciones. Si no hay punto se
  usa "Centro poblado: X". ~43 % de filas con precio ND.
- Puntos: existen CUSIANA y FLOREÑA; NO existe SPEC/FSRU (el GNL importado
  no aparece en el secundario con esos nombres). El punto con más volumen es
  MAMONAL (Cartagena); no se sabe si es gas importado (pendiente preguntar).
- Archivo: `datos/secundario.xlsx` (`config.PATRON_SECUNDARIO`); el primario
  es `datos/puntos.xlsx` (`config.PATRON_PRIMARIO`).
- Reporte: sección "Primario vs. secundario" (precio de cada punto en los
  dos mercados, diferencia %, gráfica con línea continua = primario y
  punteada = secundario; alerta si la reventa supera
  `config.ALERTA_REVENTA_PCT` = 30 %), luego el bloque del primario y el del
  secundario (este último con precio mín./máx. y margen de intermediación).
- Robot: descarga los dos mercados por separado; si uno falla, el otro
  sigue. Deja `estado_descarga.json` ({"primario": "ok"/"fallo", ...}); el
  reporte avisa solo del mercado que falló. Fotos: `capturas/primario_NN_*`
  y `capturas/secundario_NN_*`.
- Primera prueba real del secundario (28/10/2026): el robot encontró las
  cajitas (`input.date-slicer-input`, aria-label "Fecha de finalización.
  Intervalo de entrada disponible 01/01/2024 a 28/10/2026", formato
  dd/MM/yyyy), pero al presionar Enter se abrió un calendario
  (`cdk-overlay-backdrop`) que tapaba la 2.ª cajita, y el menú `nav.navbar`
  del BEC también estorbaba los clics. Arreglo: `fill` sin clic + Enter +
  Escape, se esconde `nav.navbar` con CSS, y se ajustan las fechas al rango
  que anuncia el aria-label. Segunda prueba real: las fechas quedaron bien
  (el tablero ahora permite desde 01/01/2025), pero el calendario NO se
  cerró con Escape y su `cdk-overlay-backdrop` bloqueó el hover sobre
  "Tabla de resultados". Arreglo: `cerrar_ventanitas()` (clic forzado en el
  backdrop → Escape → como último recurso quitar `.cdk-overlay-backdrop` y
  `.cdk-overlay-pane` del DOM), llamado después de cada fecha y antes de
  abrir el menú de la tabla. Falta confirmarlo con la tercera prueba real.
- Hallazgo: en sep-2026 Cusiana se revendió a 21,63 USD/MBTU en el
  secundario vs 8,89 en el primario (+143 %).

## Reporte SEMANAL del mercado secundario (agregado el 29/10/2026)

- Pedido del usuario: un reporte aparte, solo del secundario, semanal. El
  reporte mensual NO cambia.
- `reporte_semanal_secundario.py`: cubre la última semana completa (lunes a
  domingo; `pd.Period(..., freq="W-SUN")`), o `--semana AAAA-MM-DD`.
  Truco: pone la semana en la columna "mes" para reutilizar las funciones
  de `generar_reporte.py` (resumen_mensual, resumen_por_modalidad,
  grafica_dispersion_puntos, armar_html, etc.). Compara con la semana
  anterior y con el promedio de las 4 semanas previas; alertas con los
  mismos umbrales de config. Gráficas: día por día (precio ponderado + franja
  mín.–máx.), dispersión de la semana, precio y cantidad de las últimas 12
  semanas. Avisa si los datos del BEC no cubren toda la semana (el BEC
  publica con ~1 día de retraso). Puntos: Cusiana y Floreña (el GNL no está
  en el secundario).
- `descargar_bec.py --solo secundario` descarga solo ese tablero.
- Despertador: `.github/workflows/reporte_gas_semanal.yml`, cron
  `0 15 * * 1` (lunes 10 a. m. Colombia), botón manual con `semana` y
  `solo_descargar`. Commit de `datos/secundario.xlsx`.
- Destinatarios: los dos reportes usan el secreto `CORREO_DESTINO_GAS`
  (solo para el proyecto de gas; `CORREO_DESTINO` es de los otros proyectos).
- `armar_html` acepta `fuente=` para cambiar la letra pequeña del final.

## Punto Mamonal (agregado el 29/10/2026)

- `"Mamonal": ["mamonal"]`, color `#0F766E`. Solo existe en el SECUNDARIO
  (punto `MAMONAL`, el de mayor volumen); en el primario no hay ningún
  punto con ese nombre.
- Para que un punto que no existe en un mercado no ensucie el reporte, el
  primario ahora también usa `avisar=False, solo_con_datos=True`. El aviso
  de "no encontrado" sale solo si un punto no aparece en NINGÚN mercado.
- `comparar_mercados` y `grafica_primario_vs_secundario` recorren los puntos
  de los dos mercados; Mamonal sale como "solo se negocia en el secundario".
- Observación (sin confirmar): el precio de reventa en Mamonal sigue de cerca
  al del GNL importado del primario (ago-2026: 23,69 vs 24,97), lo que
  sugiere que allí se revende gas importado. Pendiente confirmar con el BEC.

## Informe de un periodo (agregado el 31/10/2026)

- `reporte_periodo.py --desde AAAA-MM --hasta AAAA-MM [--enviar]`: informe
  puntual (no automático) de varios meses "pegados" en línea de tiempo.
  Primer uso: septiembre y octubre de 2026.
- Contenido: mes contra mes (secundario, primario y cruce primario vs.
  secundario), línea de tiempo diaria del secundario (precio y cantidad,
  con línea punteada en el cambio de mes y meses sombreados), semana a
  semana (gráfica + tabla, semanas de los extremos recortadas al periodo),
  frases por punto (cambio de precio y cantidad, margen, día más caro, día
  de más volumen, precio máximo pagado) y lista de negociaciones del
  primario (el BEC no publica el día, solo el mes).
- Al inicio del informe: un CUADRO RESUMEN por cada mes (`cuadro_mes_html`),
  con encabezado azul de dos niveles: Punto | Mercado primario (cantidad,
  precio) | Mercado secundario (cantidad, precio) | Diferencia (secundario
  vs. primario, ▲ rojo / ▼ verde). "No existe" si el punto no aparece en
  ese mercado ("No se negocia en el secundario" para el secundario); «–» si
  existe pero no tuvo negocios ese mes. Diseño pedido por el usuario con una
  imagen de referencia (31/10/2026).
- No tiene despertador; se corre a mano o se le puede crear uno con botón
  manual si el usuario lo pide.

## Informe mensual de ENERGÍA INYECTADA (agregado el 02/12/2026)

- Información operativa (lo que FLUYE, no lo contratado). BEC → Información
  Operativa → Producción → Energía Inyectada
  (https://www.bmcbec.com.co/informaci%C3%B3n-operativa/energ%C3%ADa-inyectada).
  Tabla sin título: Fecha | Tipo de Producción (NACIONAL/IMPORTADO) | Punto
  de Entrega | Fuente (campo) | Energía (MBTU, diaria). El tablero muestra
  siempre los últimos 12 meses (no hay que poner fechas) y trae un filtro
  por defecto "Punto de Entrega no es SPEC_CGI". El BEC la actualiza en los
  primeros 5 días hábiles de cada mes.
- Puntos PROPIOS de este informe (constante `PUNTOS` en el archivo, NO usa
  config.PUNTOS_SEGUIMIENTO): Cusiana, Cupiagua (incluye "PK8 CUPIAGUA", siempre
  en 0; ~93 GBTUD/día en oct-2026), Floreña y Cartagena (GNL importado) = SPEC.
  Mamonal se quitó a pedido del usuario (02/12/2026): no existe en la energía
  inyectada porque es punto de entrega. Los otros informes NO cambiaron.
  Color Cupiagua #0E9F8E (paleta de 4 validada).
  Existe un "punto" "No Inyectado al SNT" (campos aislados, ~104 GBTUD/día
  en oct-2026): se excluye del total del SNT y se menciona aparte.
- `reporte_energia_inyectada.py`: `leer_energia`, `--mes`, `--enviar`,
  `--ya-enviado` (sale con código 0 si `datos/energia_inyectada.xlsx` ya trae
  el mes completo). Si el BEC aún no publicó el mes completo, no hace nada.
  Contenido: cuadro resumen (promedio diario, vs. mes anterior, vs. 12
  meses, mín.–máx., % del total), país nacional vs. importado (barras
  apiladas 12 meses), gráficas pequeñas por punto (día por día y 12 meses;
  separadas porque las escalas son muy distintas), frases por punto.
  Alertas: promedio ±15 % vs. 12 meses; días con menos del 50 % del promedio.
  Colores propios validados (Cusiana #2F6BD8, Floreña #C2410C, SPEC #7C3AED).
- SIN archivo de constancia (el usuario no la quiso): la señal de "ya se
  envió" es el propio `datos/energia_inyectada.xlsx`, que solo se guarda en
  el repo cuando se envía el informe del mes pasado.
- Primera corrida real (09/12/2026): el robot abrió un «…» cuyo menú no tenía
  "Exportar datos" (otra gráfica de la página). Arreglo en
  `abrir_menu_de_la_tabla`: junta todos los «…» visibles, los ordena del más
  cercano al texto ancla al más lejano y se queda con el primero cuyo menú
  tenga "Exportar datos" (si no, Escape y el siguiente). Fotos
  `menu_sin_exportar_N`. Las fotos de esa corrida mostraron que el «…» abierto
  era el del panel "Filtros" (menú "Ordenar de la A a la Z"): ahora se mide
  la distancia a la esquina superior derecha del contenedor de la tabla
  (clase visualContainer) y se pasa el mouse por el centro y esa esquina.
  Las mismas fotos mostraron que al robot el tablero le abrió con fechas
  01/12/2025–28/02/2026: la ficha de energía ahora escribe fechas (día 1 del
  mismo mes del año pasado → hoy) y `revisar_energia` rechaza el archivo si
  no llega al menos al último día del antepenúltimo mes. Falta confirmarlo
  con la siguiente corrida real.
- Robot: `descargar_bec.py --solo energia` (ficha con `ancla: "Energía (MBTU)"`
  y `solo_si_se_pide: True`, así sin --solo sigue bajando solo primario y
  secundario). `esperar_tabla`, `abrir_tablero` y `abrir_menu_de_la_tabla`
  aceptan `ancla` (por defecto "Tabla de resultados").
- Despertador: `.github/workflows/reporte_gas_energia.yml`, respaldo
  `17 13,19 1-10 * *`; cron-job.org días 1–10 a las 8:00 y 14:00 Bogotá con
  body `{"ref":"master","inputs":{"automatico":"true"}}`. Destinatario por
  defecto: `CORREO_PERSONAL` ("Solo a mí"; el usuario no eligió grupo).
- Hallazgo útil: Floreña inyecta ~10 GBTUD/día (oct-2026, bajando), así que
  los 20 GBTUD interrumpibles negociados en el secundario el 27/11/2026 son
  el doble de su producción diaria.

## Pendientes (en orden sugerido)

1. ~~Prueba real del correo~~: hecha, funcionó.
2. ~~Datos por punto~~: hecho. Se usa la Tabla de resultados de la pestaña
   "Puntos" (Información Transaccional → Mercado Primario → Información de
   Suministro → pestaña "Puntos"), exportada SIN filtrar (1 archivo, ~100
   puntos, desde 2015); el programa filtra solo. Guardada como
   `datos/puntos.xlsx`.
3. **Mercado secundario**: agregar al reporte (sección aparte en el BEC).
4. **Robot de descarga (Etapa 4)**: construido. El workflow ahora: portero
   (último día hábil, o siempre si es manual) → instala Chromium → robot
   (`continue-on-error`) → si salió bien, commit de `datos/puntos.xlsx`
   (`permissions: contents: write`, `git pull --rebase` antes del push) →
   reporte con `DESCARGA_FALLIDA=1` si el robot falló (aviso en el reporte y
   asunto "[DATOS SIN ACTUALIZAR]") → sube fotos (`fotos-del-robot`) y
   reporte como artifacts. Botón manual con opción `solo_descargar`.
   Primera prueba real (28/10/2026): encontró el iframe, pero al abrir su URL aparte no apareció "Tabla de resultados" en 120 s. Se cambió a plan A = trabajar dentro del iframe en la página del BEC (`locator.content_frame`), plan B = abrir la URL aparte. FALTA confirmar con la segunda prueba real; si falla, revisar las fotos
   del artifact y ajustar selectores. Nota: la página "Cubos" del BEC no
   permite acceso automático (robots); la de Información Suministro sí.
5. **Histórico**: guardar una copia de los datos de cada mes para detectar
   registros tardíos y revisiones de meses anteriores.

### Lecciones del robot de energía (segunda corrida real, 9 dic 2026)
- Al cerrar el calendario, un clic en el MEDIO del vidrio cayó sobre una barra de la gráfica y filtró el tablero a un solo día. Ahora `cerrar_ventanitas` hace clic en la esquina (3,3) y `limpiar_seleccion` hace clic en un lugar vacío antes de exportar.
- El «…» de la gráfica también tiene "Exportar datos". `exportar_tabla` prueba los «…» del más cercano al encabezado de la tabla al más lejano, exporta y revisa el archivo (`revisar_energia` exige columnas punto y fuente); si no sirve, prueba el siguiente.
- Solo se usa la opción "Exportar datos" que está VISIBLE (hay una por menú).
- Tercera corrida real (9 dic): el «…» de la tabla nunca apareció y el menú de la gráfica se quedó ABIERTO después de exportar, así que los botones siguientes volvían a exportar la gráfica. Ahora `exportar_tabla` tiene 3 planes: (1) subir desde el encabezado de la tabla "cajita por cajita" hasta la primera que tenga un «…» (ese es el de la tabla) y hacer clic normal / forzado / por dentro; (2) clic derecho sobre una fila; (3) probar los demás «…» por cercanía. `cerrar_menu` cierra el menú pegado (Escape, clic en lugar vacío) y el aviso "Exportación correcta" entre intentos.
