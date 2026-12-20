# /// script
# [tool.marimo.opengraph]
# title = "Calibration curve (interactive)"
# description = "Interactive calibration report with Plotly and a microscope photo gallery."
# ///

import marimo

__generated_with = "0.25.2"
app = marimo.App(
    width="full",
    app_title="EGOFET — Calibration curve (interactive)",
    layout_file="layouts/04_calibration_report_plotly.slides.json",
    css_file="04_calibration_report_plotly.css",
)


@app.cell(hide_code=True)
def _():
    import base64
    import io
    import os
    import sys
    from pathlib import Path

    import marimo as mo
    from PIL import Image

    return Image, Path, base64, io, mo, os, sys


@app.cell(hide_code=True)
def _(Path, os, sys):
    def _find_project_root(marker="src"):
        cwd = Path(os.getcwd()).resolve()
        for parent in [cwd, *cwd.parents]:
            if (parent / marker).is_dir():
                return parent
        raise FileNotFoundError(f"No se encontró un directorio con '{marker}'")

    _PROJECT_ROOT = _find_project_root()
    if str(_PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(_PROJECT_ROOT))

    from src import plotting_plotly as ppl
    from src.calibration import (
        V_WINDOW_SIDE,
        calibration_frame,
        calibration_measurements,
        extract_reading,
        fit_calibration,
        get_batch_name,
        gm_table,
        parse_measurement_name,
        pick_v_read,
    )
    from src.readers.keithley_dean import list_measurements

    data_folder = _PROJECT_ROOT / "data" / "raw"
    hdf5_files = sorted(p.name for p in data_folder.glob("*.hdf5"))

    default_file = "2026-12-04_sensing_control.hdf5"
    if default_file not in hdf5_files:
        default_file = "calibration_curve_example.hdf5"
    if default_file not in hdf5_files:
        default_file = hdf5_files[0] if hdf5_files else None

    photos_root = _PROJECT_ROOT / "data" / "photos"

    return (
        V_WINDOW_SIDE,
        calibration_frame,
        calibration_measurements,
        data_folder,
        default_file,
        extract_reading,
        fit_calibration,
        get_batch_name,
        gm_table,
        hdf5_files,
        list_measurements,
        parse_measurement_name,
        photos_root,
        pick_v_read,
        ppl,
    )


@app.cell(hide_code=True)
def _(mo, photos_root):
    _exts = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
    _files = sorted(
        p
        for p in photos_root.rglob("*")
        if p.is_file() and p.suffix.lower() in _exts
    )

    # Directorios (carpetas/subcarpetas) que contienen imágenes, directa o
    # indirectamente. "(raíz)" representa data/photos/.
    _dirs = set()
    for _p in _files:
        _d = _p.parent
        while _d >= photos_root:
            _dirs.add(_d)
            _d = _d.parent
    _dirs = sorted(_dirs)
    folder_options = [
        "(raíz)" if d == photos_root else d.relative_to(photos_root).as_posix()
        for d in _dirs
    ]
    photo_rel = [p.relative_to(photos_root).as_posix() for p in _files]

    def _images_under(value: str):
        base = photos_root if value == "(raíz)" else photos_root / value
        return [rel for rel in photo_rel if base in (photos_root / rel).parents]

    # Carpeta por defecto: la primera que no es la raíz.
    default_folder = next(
        (o for o in folder_options if o != "(raíz)"), "(raíz)"
    )

    _default_images = _images_under(default_folder)
    default_image = _default_images[0] if _default_images else None

    get_folder, set_folder = mo.state(default_folder, allow_self_loops=True)
    get_image, set_image = mo.state(default_image, allow_self_loops=True)
    get_exclude, set_exclude = mo.state([], allow_self_loops=True)
    get_ncols, set_ncols = mo.state(3, allow_self_loops=True)

    return (
        folder_options,
        get_exclude,
        get_folder,
        get_image,
        get_ncols,
        photo_rel,
        set_exclude,
        set_folder,
        set_image,
        set_ncols,
    )


@app.cell(hide_code=True)
def _(data_folder, default_file, hdf5_files, mo):
    mo.stop(
        not hdf5_files,
        mo.callout(
            mo.md(f"No se encontraron archivos `.hdf5` en `{data_folder}`"),
            kind="warn",
        ),
    )

    file_widget = mo.ui.dropdown(
        options=hdf5_files,
        value=default_file,
        label="Archivo HDF5",
        searchable=True,
        full_width=True,
    )

    mo.vstack(
        [
            mo.md(r"""# Curva de calibración — EGOFET

    Reporte interactivo de la construcción de una curva de calibración a partir
    de mediciones `transfer`. Cada paso muestra su fórmula y una figura
    interactiva (zoom, hover y descarga PNG/SVG).

    **Recorrido:** selección → fotos → transfers → transconductancia/$V_{READ}$ →
    lectura en punto → curvas por dispositivo → resultados."""),
            file_widget,
        ],
        gap=1,
    )
    return (file_widget,)


@app.cell(hide_code=True)
def _(
    calibration_measurements,
    data_folder,
    file_widget,
    get_batch_name,
    list_measurements,
    mo,
    parse_measurement_name,
):
    hdf5_path = data_folder / file_widget.value
    measurements = list_measurements(hdf5_path)
    calibration, baseline = calibration_measurements(measurements)
    batches = sorted({get_batch_name(m) for m in calibration})
    devices = sorted({parse_measurement_name(m)[0] for m in calibration})

    _issues = []
    if not calibration:
        _issues.append(
            "No se encontraron mediciones de calibración "
            "(`DnBm_<Ref|E-XX>_<sufijo>`)."
        )
    if len(batches) != 1:
        _issues.append(
            "Este reporte espera un solo batch por archivo; "
            f"hay {', '.join(batches) if batches else 'ninguno'}."
        )
    mo.stop(bool(_issues), mo.callout(mo.md("  \n".join(_issues)), kind="warn"))

    BATCH = batches[0]
    return BATCH, baseline, calibration, devices, hdf5_path, measurements


@app.cell(hide_code=True)
def _(
    Image,
    base64,
    folder_options,
    get_folder,
    get_image,
    io,
    mo,
    photo_rel,
    photos_root,
    set_folder,
    set_image,
):
    folder_widget = mo.ui.dropdown(
        options=folder_options,
        value=get_folder(),
        on_change=set_folder,
        label="Carpeta",
        searchable=True,
        full_width=True,
    )
    _folder = get_folder()
    _base = photos_root if _folder == "(raíz)" else photos_root / _folder
    _rel_under = sorted(
        rel for rel in photo_rel if _base in (photos_root / rel).parents
    )

    @mo.cache
    def _thumbnail_data_url(path_str: str, size: int = 300) -> str:
        with Image.open(path_str) as img:
            img.thumbnail((size, size))
            buf = io.BytesIO()
            img.convert("RGB").save(buf, format="JPEG", quality=70)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()

    _image = (
        get_image() if get_image() in _rel_under else (_rel_under[0] if _rel_under else None)
    )
    image_widget = mo.ui.dropdown(
        options=_rel_under,
        value=_image,
        on_change=set_image,
        label="Foto",
        searchable=True,
        full_width=True,
    )

    _thumb_cols = 5
    _rows = []
    for _i in range(0, len(_rel_under), _thumb_cols):
        _chunk = _rel_under[_i : _i + _thumb_cols]
        _rows.append(
            mo.hstack(
                [
                    mo.image(
                        _thumbnail_data_url(str(photos_root / rel)),
                        width=140,
                        caption=rel,
                    )
                    for rel in _chunk
                ],
                justify="start",
                gap=0.5,
                wrap=True,
            )
        )

    if _image:
        _full = photos_root / _image
        _preview = mo.image(src=str(_full), width=640, caption=_image)
        _download = mo.download(
            data=lambda p=_full: p.read_bytes(),
            filename=lambda p=_full: p.name,
            label=f"Descargar {_full.name}",
        )
    else:
        _preview = mo.md("")
        _download = mo.md("")

    mo.vstack(
        [
            mo.md("## Fotos del microscopio"),
            mo.md(
                f"Selecciona una carpeta o subcarpeta de `data/photos/` para ver "
                f"todas sus imágenes ({len(_rel_under)} en esta carpeta). Elige "
                f"una foto para ampliarla y usa el botón para descargarla a "
                f"resolución original."
            ),
            mo.hstack(
                [folder_widget, image_widget],
                justify="start",
                align="end",
                gap=1,
                wrap=True,
            ),
            mo.vstack(_rows, gap=0.5),
            _preview,
            _download,
        ],
        gap=1,
    )
    return


@app.cell(hide_code=True)
def _(
    BATCH,
    calibration,
    devices,
    get_exclude,
    get_ncols,
    hdf5_path,
    mo,
    parse_measurement_name,
    ppl,
    set_exclude,
    set_ncols,
):
    exclude_widget = mo.ui.multiselect(
        options=devices,
        value=get_exclude(),
        on_change=set_exclude,
        label="Dispositivos excluidos",
        full_width=True,
    )
    ncols_widget = mo.ui.slider(
        start=1,
        stop=4,
        step=1,
        value=get_ncols(),
        on_change=set_ncols,
        label="Columnas de la grilla",
        show_value=True,
    )

    _excluded = set(get_exclude())

    def _is_excluded(measurement):
        device = parse_measurement_name(measurement)[0]
        return device in _excluded or device.split("B")[0] in _excluded

    selected_measurements = [m for m in calibration if not _is_excluded(m)]
    included_devices = sorted(
        {parse_measurement_name(m)[0] for m in selected_measurements}
    )
    _ncols = get_ncols()

    if not selected_measurements:
        _grid = mo.callout(
            mo.md("No hay dispositivos seleccionados para graficar."),
            kind="warn",
        )
    else:
        _grid = ppl.plot_grid_transfers_plotly(
            hdf5_path,
            selected_measurements,
            ncols=_ncols,
            title=f"{BATCH} — transfers de calibración (forward)",
        )

    _excl = ", ".join(sorted(_excluded)) if _excluded else "ninguno"
    mo.vstack(
        [
            mo.md(rf"""## Transfers de calibración

    Cada medición barre $V_{{GS}}$ a $V_{{DS}}$ fijo y registra $I_{{DS}}$; se usa
    la rama de ida (forward) de cada réplica.

    **Archivo:** `{hdf5_path.name}` · **Batch:** {BATCH} · **Mediciones:**
    {len(selected_measurements)}/{len(calibration)} · **Dispositivos:**
    {len(included_devices)}/{len(devices)} · **Excluidos:** {_excl}"""),
            mo.hstack(
                [exclude_widget, ncols_widget],
                justify="start",
                align="end",
                gap=1,
                wrap=True,
            ),
            _grid,
        ],
        gap=1,
    )
    return selected_measurements, included_devices, ncols_widget


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""## Transconductancia y $V_{READ}$ — concepto

    La transconductancia es la derivada de la corriente respecto de la tensión
    de gate:

    $$g_m = \left.\frac{\partial I_{DS}}{\partial V_{GS}}\right|_{V_{DS}}$$

    Se calcula sobre la rama de ida de cada réplica. El punto de lectura
    $V_{READ}$ es la **mediana** del $V_{GS}$ donde $|g_m|$ es máxima, redondeada
    a 0.01 V. Usar un único $V_{READ}$ por batch hace comparables todas las
    mediciones de la calibración.
    """)
    return


@app.cell(hide_code=True)
def _(gm_table, hdf5_path, mo, pick_v_read, ppl, selected_measurements):
    df_gm = gm_table(hdf5_path, selected_measurements)
    V_READ = pick_v_read(df_gm)

    mo.stop(
        V_READ != V_READ,
        mo.callout(
            mo.md("No se pudo determinar $V_{READ}$ con las curvas disponibles."),
            kind="warn",
        ),
    )

    _fig = ppl.plot_gm_plotly(hdf5_path, selected_measurements[0], V_READ)

    mo.vstack(
        [
            mo.md(rf"""## Transconductancia y $V_{{READ}}$ — gráfica

    $g_m$ de la primera medición seleccionada (`{selected_measurements[0]}`). La
    línea roja marca $V_{{READ}} = {V_READ:.2f}$ V, el $V_{{GS}}$ donde $|g_m|$ es
    máxima."""),
            _fig,
        ],
        gap=1,
    )
    return (V_READ,)


@app.cell(hide_code=True)
def _(BATCH, V_READ, hdf5_path, mo, ncols_widget, ppl, selected_measurements):
    mo.stop(
        not selected_measurements,
        mo.callout(
            mo.md("No hay dispositivos seleccionados para graficar."),
            kind="warn",
        ),
    )
    _fig = ppl.plot_grid_vread_plotly(
        hdf5_path,
        selected_measurements,
        V_READ,
        ncols=ncols_widget.value,
        title=f"{BATCH} — lectura en $V_{{READ}}={V_READ:.2f}$ V",
    )
    mo.vstack(
        [
            mo.md(rf"""## Lectura en un punto

    La forma más directa de construir la respuesta es interpolar la corriente en
    un único $V_{{GS}}$:

    $$I_{{DS}}(V_{{READ}})$$

    Para cada medición se promedian las réplicas y se normaliza contra la
    medición `Ref` del **mismo dispositivo**:

    $$R = \frac{{I_{{DS}} - I_{{DS,0}}}}{{I_{{DS,0}}}}$$

    El punto rojo marca la lectura interpolada en cada curva."""),
            _fig,
        ],
        gap=1,
    )
    return


@app.cell(hide_code=True)
def _(
    V_READ,
    V_WINDOW_SIDE,
    extract_reading,
    fit_calibration,
    hdf5_path,
    selected_measurements,
):
    df_pts = extract_reading(
        hdf5_path, selected_measurements, V_READ, method="point"
    )
    df_win = extract_reading(
        hdf5_path,
        selected_measurements,
        V_READ,
        method="window",
        window=0.05,
        side=V_WINDOW_SIDE,
    )
    df_fits, df_batch = fit_calibration(df_pts, df_win)
    return df_pts, df_win, df_fits, df_batch


@app.cell(hide_code=True)
def _(V_READ, hdf5_path, mo, ppl, selected_measurements):
    mo.stop(
        not selected_measurements,
        mo.callout(
            mo.md("No hay dispositivos seleccionados para graficar."),
            kind="warn",
        ),
    )
    _fig = ppl.plot_curves_by_device_plotly(hdf5_path, selected_measurements, V_READ)
    mo.vstack(
        [
            mo.md(rf"""## Curvas por dispositivo

    Las mismas curvas agrupadas por dispositivo y coloreadas por condición. El
    cuadrado marca la media de $I_{{DS}}(V_{{READ}})$ de cada condición: su
    desplazamiento respecto de la `Ref` es la respuesta $R$."""),
            _fig,
        ],
        gap=1,
    )
    return


@app.cell(hide_code=True)
def _(
    BATCH,
    V_READ,
    calibration_frame,
    df_batch,
    df_fits,
    df_pts,
    included_devices,
    mo,
    ppl,
):
    _pt = df_fits[(df_fits["nivel"] == "Batch") & (df_fits["metodo"] == "Punto único")]
    if not _pt.empty:
        _row = _pt.iloc[0]
        _b = f"{_row['b']:+.4f}"
        _r2 = f"{_row['R2']:.3f}"
    else:
        _b = "—"
        _r2 = "—"

    _stats = mo.hstack(
        [
            mo.stat(BATCH, label="Batch", bordered=True),
            mo.stat(str(len(included_devices)), label="Dispositivos", bordered=True),
            mo.stat(f"{V_READ:.2f} V", label="V_READ", bordered=True),
            mo.stat(_b, label="b (sensibilidad)", bordered=True),
            mo.stat(_r2, label="R² (batch)", bordered=True),
        ],
        justify="start",
        wrap=True,
        gap=1,
    )

    _cal = calibration_frame(df_pts)
    _batch_pt = df_batch[df_batch["metodo"] == "Punto único"]
    if _cal.empty and _batch_pt.empty:
        _curves = mo.callout(
            mo.md("No hay curva de calibración con la selección actual."),
            kind="warn",
        )
    else:
        _curves = ppl.plot_calibration_plotly(_cal, _batch_pt)

    mo.vstack(
        [
            mo.md("## Resultados finales"),
            _stats,
            _curves,
        ],
        gap=1,
    )
    return


if __name__ == "__main__":
    app.run()
