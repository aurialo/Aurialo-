#!/usr/bin/env python3
"""Cola de trabajo del agente «Director creativo».

    python3 scripts/director_sync.py pendientes
        → JSON con los encargos aprobados que esperan producción (crm:produccion:* con
          encargo == "Pendiente"): producto, ángulo, ident, formato, avatar elegido, nº de
          variaciones, hooks, guion, notas y reglas creativas del producto.
    python3 scripts/director_sync.py guardar <id> /tmp/resultado.json
        → mezcla los campos del JSON en el encargo (p. ej. estado, encargo, videos, guionFinal,
          copy, titular, error) y lo guarda.
    python3 scripts/director_sync.py avatares /tmp/avatares.json
        → guarda la lista de avatares de HeyGen (crm:sistema:avatares) que la app ofrece al aprobar.
"""
import json, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

URL = "https://eaimghtolwqfuonxzfen.supabase.co/rest/v1/aurialo"
KEY = "sb_publishable_DxXd5Wa0XUOwClz8SxmYkw_thtcOA82"
H = {"apikey": KEY, "Authorization": "Bearer " + KEY, "Content-Type": "application/json"}


def get(clave_like):
    q = f"{URL}?select=clave,valor&clave=like.{urllib.parse.quote(clave_like)}&limit=2000"
    out = []
    for r in json.load(urllib.request.urlopen(urllib.request.Request(q, headers=H), timeout=60)):
        v = r["valor"]
        try: out.append((r["clave"], json.loads(v) if isinstance(v, str) else v))
        except Exception: pass
    return out


def put(clave, valor):
    now = datetime.now(timezone.utc).isoformat()
    valor["_upd"] = now; valor["_por"] = "Director creativo"
    body = json.dumps([{"clave": clave, "valor": json.dumps(valor, ensure_ascii=False), "actualizado": now}]).encode()
    urllib.request.urlopen(urllib.request.Request(URL, data=body, method="POST", headers={**H, "Prefer": "resolution=merge-duplicates,return=minimal"}), timeout=30).read()


def main():
    cmd = sys.argv[1]
    if cmd == "pendientes":
        items = [v for _, v in get("crm:produccion:*") if v.get("encargo") == "Pendiente"]
        print(json.dumps({"encargos": items}, ensure_ascii=False, indent=1))
    elif cmd == "guardar":
        pid, path = sys.argv[2], sys.argv[3]
        cur = dict(get(f"crm:produccion:{pid}")).get(f"crm:produccion:{pid}")
        if not cur: raise SystemExit(f"No existe el encargo {pid}")
        cur.update(json.load(open(path, encoding="utf-8")))
        put(f"crm:produccion:{pid}", cur)
        print(json.dumps({"ok": True, "id": pid, "estado": cur.get("estado"), "encargo": cur.get("encargo")}, ensure_ascii=False))
    elif cmd == "avatares":
        lista = json.load(open(sys.argv[2], encoding="utf-8"))
        put("crm:sistema:avatares", {"id": "avatares", "fecha": datetime.now(timezone.utc).isoformat(), "lista": lista})
        print(json.dumps({"ok": True, "avatares": len(lista)}))


if __name__ == "__main__":
    main()
