#!/usr/bin/env python3
"""
fix_zip_structure.py

Revisa TODOS los .zip dentro de la carpeta zips/ de tu repositorio LarsanRepository
y corrige la carpeta raíz interna para que coincida EXACTAMENTE con el nombre
del archivo zip (sin la extensión .zip).

Esto es necesario porque Kodi, al instalar un addon desde una URL de zip,
busca dentro del zip una carpeta con el MISMO NOMBRE que el archivo zip
(incluyendo el sufijo de versión). Si la carpeta interna no coincide,
la instalación falla con:
    "Unable to load 'zip://.../<nombre-zip>/addon.xml' - Failed to open file"

USO:
    1. Coloca este script en la raíz de tu repositorio local (donde está la carpeta zips/)
    2. Ejecuta:  python fix_zip_structure.py
    3. Revisa el resumen al final. Los zips corregidos quedan listos para
       commit + push con GitHub Desktop.

No requiere librerías externas (solo usa zipfile, que viene con Python).
"""

import zipfile
import shutil
import tempfile
import os
from pathlib import Path

ZIPS_DIR = Path("zips")


def get_top_level_folders(zip_path):
    """Devuelve el conjunto de carpetas de primer nivel dentro del zip."""
    folders = set()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            # Ignorar basura típica de macOS/Windows
            if name.startswith("__MACOSX/") or name.startswith("."):
                continue
            parts = name.split("/")
            if parts[0]:
                folders.add(parts[0])
    return folders


def rebuild_zip_with_correct_root(zip_path, expected_root):
    """
    Extrae el zip, renombra (o crea) la carpeta raíz para que coincida con
    expected_root, y vuelve a comprimir en el mismo path.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        extract_dir = tmpdir / "extracted"
        extract_dir.mkdir()

        with zipfile.ZipFile(zip_path, "r") as zf:
            zf.extractall(extract_dir)

        # Limpiar basura de macOS si existe
        macosx = extract_dir / "__MACOSX"
        if macosx.exists():
            shutil.rmtree(macosx)

        top_items = [p for p in extract_dir.iterdir()]
        # Caso normal: un único folder raíz con nombre incorrecto -> renombrar
        if len(top_items) == 1 and top_items[0].is_dir():
            source_folder = top_items[0]
        else:
            # No hay una única carpeta raíz: envolvemos todo el contenido
            # en una nueva carpeta con el nombre correcto.
            source_folder = extract_dir  # usaremos todo el contenido tal cual

        new_root = tmpdir / expected_root
        if source_folder == extract_dir:
            new_root.mkdir()
            for item in top_items:
                shutil.move(str(item), str(new_root / item.name))
        else:
            shutil.move(str(source_folder), str(new_root))

        # Recomprimir
        backup_path = zip_path.with_suffix(".zip.bak")
        shutil.copy2(zip_path, backup_path)

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for file_path in new_root.rglob("*"):
                if file_path.is_file():
                    arcname = file_path.relative_to(tmpdir)
                    zf.write(file_path, arcname)

        return backup_path


def main():
    if not ZIPS_DIR.exists():
        print(f"ERROR: no encuentro la carpeta '{ZIPS_DIR}'. "
              f"Ejecuta este script desde la raíz de tu repositorio local.")
        return

    all_zip_files = sorted(ZIPS_DIR.rglob("*.zip"))
    if not all_zip_files:
        print("No se encontraron archivos .zip dentro de zips/.")
        return

    print(f"Encontrados {len(all_zip_files)} zip(s). Revisando estructura interna...\n")

    fixed = []
    ok = []
    errors = []

    for zip_path in all_zip_files:
        expected_root = zip_path.stem  # nombre del archivo sin ".zip"
        try:
            top_folders = get_top_level_folders(zip_path)
        except zipfile.BadZipFile:
            errors.append((zip_path, "Archivo zip corrupto o inválido"))
            continue

        if top_folders == {expected_root}:
            ok.append(zip_path)
            continue

        # Estructura incorrecta -> corregir
        print(f"[CORRIGIENDO] {zip_path}")
        print(f"    Carpeta(s) encontrada(s): {sorted(top_folders)}")
        print(f"    Carpeta esperada:         {expected_root}")
        try:
            backup_path = rebuild_zip_with_correct_root(zip_path, expected_root)
            print(f"    -> Corregido. Copia de seguridad guardada en: {backup_path}\n")
            fixed.append(zip_path)
        except Exception as e:
            errors.append((zip_path, str(e)))
            print(f"    -> ERROR al corregir: {e}\n")

    print("=" * 60)
    print("RESUMEN")
    print("=" * 60)
    print(f"OK sin cambios:   {len(ok)}")
    for p in ok:
        print(f"   - {p}")
    print(f"\nCorregidos:       {len(fixed)}")
    for p in fixed:
        print(f"   - {p}  (backup: {p.with_suffix('.zip.bak')})")
    print(f"\nErrores:          {len(errors)}")
    for p, err in errors:
        print(f"   - {p}: {err}")

    if fixed:
        print("\nSiguiente paso: revisa los zips corregidos, borra los .bak si todo "
              "está bien, y haz commit + push con GitHub Desktop.")
    else:
        print("\nTodos los zips ya tenían la estructura correcta.")


if __name__ == "__main__":
    main()