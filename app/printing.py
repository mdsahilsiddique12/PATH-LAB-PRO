import os
import subprocess
import sys
from pathlib import Path


def _has_printer():
    try:
        import win32print  # type: ignore
    except Exception:
        return None
    try:
        return win32print.GetDefaultPrinter()
    except Exception:
        return None


def list_windows_printers():
    try:
        import win32print  # type: ignore

        printers = win32print.EnumPrinters(
            win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        )
        return [p[2] for p in printers if len(p) > 2 and p[2]]
    except Exception:
        return []


def resolve_target_printer(configured_name=""):
    names = list_windows_printers()
    configured = str(configured_name or "").strip()
    if configured:
        for n in names:
            if n == configured or n.lower() == configured.lower():
                return n, names
    default_printer = _has_printer()
    if default_printer:
        return default_printer, names
    if names:
        return names[0], names
    return "", names


def _print_docx_word_com(docx_path: Path, printer_name: str):
    try:
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore
    except Exception as exc:
        return False, f"Word COM unavailable: {exc}"

    com_inited = False
    word = None
    doc = None
    prev_printer = None
    try:
        pythoncom.CoInitialize()
        com_inited = True
        word = win32com.client.DispatchEx("Word.Application")
        word.Visible = False
        word.DisplayAlerts = 0
        if printer_name:
            try:
                prev_printer = word.ActivePrinter
                word.ActivePrinter = printer_name
            except Exception:
                # Some drivers include " on Ne0x:"; fall back to Word's active printer
                pass
        doc = word.Documents.Open(
            str(docx_path),
            ReadOnly=True,
            AddToRecentFiles=False,
        )
        doc.PrintOut(Background=False)
        return True, ""
    except Exception as exc:
        return False, str(exc)
    finally:
        try:
            if doc is not None:
                doc.Close(SaveChanges=False)
        except Exception:
            pass
        try:
            if word is not None and prev_printer:
                word.ActivePrinter = prev_printer
        except Exception:
            pass
        try:
            if word is not None:
                word.Quit(SaveChanges=False)
        except Exception:
            pass
        if com_inited:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def _print_docx_libreoffice(docx_path: Path, printer_name: str, libreoffice_exe: str):
    if not libreoffice_exe or not Path(libreoffice_exe).exists():
        return False, "LibreOffice executable not found."
    cmd = [
        str(libreoffice_exe),
        "--headless",
        "--nologo",
        "--nofirststartwizard",
    ]
    if printer_name:
        cmd.extend(["--pt", str(printer_name), str(docx_path)])
    else:
        cmd.extend(["-p", str(docx_path)])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode == 0:
            return True, ""
        err = (proc.stderr or proc.stdout or "").strip()
        return False, err or f"LibreOffice exited with code {proc.returncode}"
    except Exception as exc:
        return False, str(exc)


def _print_file_windows_shell(file_path: Path, printer_name: str):
    try:
        import win32api  # type: ignore

        if printer_name:
            rc = win32api.ShellExecute(
                0,
                "printto",
                str(file_path),
                f'"{printer_name}"',
                str(file_path.parent),
                0,
            )
            if isinstance(rc, int) and rc > 32:
                return True, ""
        rc = win32api.ShellExecute(
            0,
            "print",
            str(file_path),
            None,
            str(file_path.parent),
            0,
        )
        if isinstance(rc, int) and rc > 32:
            return True, ""
        return False, f"Windows ShellExecute print returned code {rc}"
    except Exception as exc:
        try:
            os.startfile(str(file_path), "print")  # type: ignore[attr-defined]
            return True, ""
        except Exception as exc2:
            return False, f"{exc}; {exc2}"


def print_docx(path, printer_name="", logger=None, libreoffice_exe=None):
    target = Path(str(path or "")).expanduser()
    try:
        target = target.resolve()
    except Exception:
        pass
    if not str(path or "").strip() or not target.exists():
        return {
            "ok": False,
            "message": f"DOCX report file not found at '{target}'.",
            "path": str(target),
        }

    if not sys.platform.startswith("win"):
        cmd = ["lp"]
        if printer_name:
            cmd.extend(["-d", str(printer_name)])
        cmd.append(str(target))
        try:
            subprocess.run(cmd, check=True)
            return {
                "ok": True,
                "message": f"Sent '{target.name}' to printer.",
                "path": str(target),
                "printer": printer_name or "default",
            }
        except Exception as exc:
            return {"ok": False, "message": f"Print failed: {exc}", "path": str(target)}

    target_printer, available_printers = resolve_target_printer(printer_name)
    if not available_printers and not target_printer:
        return {
            "ok": False,
            "message": "No printer detected. Connect a printer in Windows or open the DOCX report manually.",
            "path": str(target),
        }

    errors = []

    ok, err = _print_docx_word_com(target, target_printer)
    if ok:
        return {
            "ok": True,
            "engine": "word_com",
            "printer": target_printer,
            "path": str(target),
            "message": f"Sent '{target.name}' to printer ({target_printer}).",
        }
    if err:
        errors.append(f"Word: {err}")

    if libreoffice_exe:
        ok, err = _print_docx_libreoffice(target, target_printer, str(libreoffice_exe))
        if ok:
            return {
                "ok": True,
                "engine": "libreoffice",
                "printer": target_printer,
                "path": str(target),
                "message": f"Sent '{target.name}' to printer ({target_printer}).",
            }
        if err:
            errors.append(f"LibreOffice: {err}")

    ok, err = _print_file_windows_shell(target, target_printer)
    if ok:
        return {
            "ok": True,
            "engine": "windows_shell",
            "printer": target_printer,
            "path": str(target),
            "message": f"Sent '{target.name}' to printer ({target_printer}).",
        }
    if err:
        errors.append(f"Shell: {err}")

    detail = " | ".join(errors) if errors else "Unknown print error."
    if logger:
        try:
            logger(f"DOCX print failed for {target}: {detail}")
        except Exception:
            pass
    return {
        "ok": False,
        "message": f"Unable to print '{target.name}' directly ({detail}). Ensure Microsoft Word or LibreOffice is installed and printer is ready.",
        "path": str(target),
        "printer": target_printer,
    }


def print_pdf(path, logger):
    printer = _has_printer()
    if printer is None:
        logger("No printer detected. Opening PDF instead.")
        try:
            os.startfile(path, "open")
        except Exception:
            pass
        return False
    try:
        os.startfile(path, "print")
        return True
    except Exception as e:
        logger(f"Print failed: {e}")
        try:
            os.startfile(path, "open")
        except Exception:
            pass
        return False
