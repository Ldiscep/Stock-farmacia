"""Inicia el sistema en la red local.

    python servidor.py            (puerto 8000)
    python servidor.py 8080       (otro puerto)

Las demás computadoras entran con el navegador a http://<nombre-o-IP-de-esta-PC>:8000
"""
import os
import socket
import sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")


def direcciones():
    nombre = socket.gethostname()
    ips = set()
    try:
        for info in socket.getaddrinfo(nombre, None, socket.AF_INET):
            ips.add(info[4][0])
    except socket.gaierror:
        pass
    try:  # IP de la interfaz que sale a la red
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    ips.discard("127.0.0.1")
    return nombre, sorted(ips)


def main():
    # La consola de Windows puede no ser UTF-8: que nunca falle por un acento.
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    puerto = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("FARMACIA_PUERTO", 8000))

    import django
    django.setup()
    from django.core.management import call_command

    print("Preparando la base de datos...")
    call_command("migrate", interactive=False, verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)

    from waitress import serve
    from config.wsgi import application

    nombre, ips = direcciones()
    print("\n  Farmacia · Control de stock")
    print("  ---------------------------------------------")
    print(f"  En esta PC:          http://localhost:{puerto}")
    print(f"  Desde otras PCs:     http://{nombre}:{puerto}")
    for ip in ips:
        print(f"                       http://{ip}:{puerto}")
    print("  ---------------------------------------------")
    print("  Dejá esta ventana abierta mientras se use el sistema.")
    print("  Para detenerlo: Ctrl+C\n")
    serve(application, host="0.0.0.0", port=puerto, threads=8, ident="farmacia")


if __name__ == "__main__":
    main()
