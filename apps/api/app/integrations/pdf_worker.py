"""Child process that parses one untrusted PDF (read from stdin) and prints a JSON result.

Run by app.integrations.pdf.run_isolated, which kills it on timeout: a hostile file can never
keep a thread of the API or the worker busy. On Linux (the containers) the process also gets
hard CPU and memory limits."""

import json
import sys


def _limit_resources(cpu_seconds: int) -> None:
    if sys.platform == "win32":  # development machines: the parent's kill still applies
        return
    import resource

    memory = 1024 * 1024 * 1024  # 1 GiB address space
    resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 1))


def main() -> None:
    mode, cpu_seconds = sys.argv[1], int(sys.argv[2])
    _limit_resources(cpu_seconds)
    from app.integrations import pdf

    data = sys.stdin.buffer.read()
    try:
        if mode == "inspect":
            result: dict[str, object] = {"ok": True, "pages": pdf.inspect_pdf(data)}
        else:
            result = {"ok": True, "text": pdf.extract_text(data)}
    except pdf.PdfRejectedError as exc:
        result = {"ok": False, "code": exc.code, "detail": exc.detail}
    except MemoryError:
        result = {"ok": False, "code": "invalid_pdf", "detail": "Ce PDF est trop lourd à analyser."}
    sys.stdout.write(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
