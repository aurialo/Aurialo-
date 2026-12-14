#!/usr/bin/env python3
"""Nómina del equipo logístico de Aurialo (Florencia y Mayra) → CRM.

Uso:
    python3 scripts/nomina_sync.py horas.xlsx pedidos.txt [--dry-run]

horas.xlsx  = el Sheet "Registro horas equipo logístico Aurialo" exportado a Excel (conector de
              Google Drive, download_file_content). Se leen las filas diarias para sumar las horas
              del periodo de nómina, que va del día 12 de un mes al 11 del siguiente.
              (Un .txt con el texto del Sheet sigue valiendo, pero solo trae totales por mes natural.)
pedidos.txt = contenido del Sheet "PEDIDOS E INCIDENCIAS" (pestaña Carritos recuperados).

Reglas de pago (las mismas que muestra el CRM, ver config.js → nomina):
  - 3 € por hora trabajada. Periodo de horas: del 12 de un mes al 11 del siguiente; se paga el día 12.
  - 0,50 € por carrito recuperado que acaba ENTREGADO (cuenta en el mes en que se ve entregado
    por primera vez), a partes iguales entre las dos.
  - Bonus sobre el beneficio neto del mes (Beeping): confirmación ≥ 80 % → 5 %, ≥ 88 % → 10 %;
    entrega ≥ 80 % → 5 %, ≥ 85 % → 10 %. Se reparte a partes iguales. Bonus y carritos se pagan
    más tarde (día 25 del mes siguiente) porque hasta entonces hay pedidos en el aire.
Guarda crm:sistema:nomina y crea/actualiza en Gastos los dos pagos de cada mes (si no están pagados).
"""
import json, re, sys, unicodedata, urllib.request, urllib.parse
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

URL = "https://eaimghtolwqfuonxzfen.supabase.co/rest/v1/aurialo"
KEY = "sb_publishable_DxXd5Wa0XUOwClz8SxmYkw_thtcOA82"
H = {"apikey": KEY, "Authorization": "Bearer " + KEY, "Content-Type": "application/json"}

EQUIPO = ["Florencia", "Mayra"]
PRECIO_HORA = 3.0
PRECIO_CARRITO = 0.5
DIA_PAGO_HORAS = 12
DIA_CORTE_HORAS = 12   # el periodo de horas empieza el día 12 y acaba el 11 del mes siguiente
DIA_PAGO_BONUS = 25
TRAMOS_CONF = [(0.88, 0.10), (0.80, 0.05)]
TRAMOS_ENT = [(0.85, 0.10), (0.80, 0.05)]
MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
         "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
NOMBRE_MES = {v: k for k, v in MESES.items()}


def num(s):
    s = str(s or "").strip().replace(".", "").replace(",", ".") if "," in str(s or "") else str(s or "").strip()
    try: return float(s)
    except ValueError: return 0.0


def norm(s):
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower()


def get(clave):
    q = URL + "?select=valor&clave=eq." + urllib.parse.quote(clave)
    rows = json.load(urllib.request.urlopen(urllib.request.Request(q, headers=H), timeout=30))
    if not rows: return None
    v = rows[0]["valor"]
    return json.loads(v) if isinstance(v, str) else v


def put(clave, valor, dry):
    if dry: return
    body = json.dumps([{"clave": clave, "valor": valor, "actualizado": datetime.now(timezone.utc).isoformat()}]).encode()
    req = urllib.request.Request(URL, data=body, method="POST",
                                 headers={**H, "Prefer": "resolution=merge-duplicates,return=minimal"})
    urllib.request.urlopen(req, timeout=30).read()


def horas_total(b):
    """Total horas del mes en cualquiera de los formatos: duración de Drive, 30:38 o 8,00."""
    m = re.search(r"Total horas del mes[^\n]*?hours=\"(\d+)\"\s+minutes=\"(\d+)\"(?:\s+seconds=\"(\d+)\")?", b)
    if m: return round(int(m.group(1)) + int(m.group(2)) / 60 + int(m.group(3) or 0) / 3600, 4)
    m = re.search(r"Total horas del mes\W+(\d+):(\d{2})", b)
    if m: return round(int(m.group(1)) + int(m.group(2)) / 60, 4)
    m = re.search(r"Total horas del mes\W+([\d.,]+)", b)
    return num(m.group(1)) if m else 0.0


def parse_horas(txt):
    """{'2026-11': {'Florencia': {'horas': 8.0, 'dias': 3}, ...}}"""
    out = {}
    bloques = re.split(r"(?=Registro diario de )", txt)
    for b in bloques[1:]:
        m = re.match(r"Registro diario de (\w+), (\w+) (\d{4})", b)
        if not m: continue
        persona, mes, anio = m.group(1), MESES.get(norm(m.group(2))), int(m.group(3))
        if not mes: continue
        d = re.search(r"D.as trabajados\W+(\d+)", b)
        k = f"{anio}-{mes:02d}"
        out.setdefault(k, {})[persona] = {"horas": horas_total(b), "dias": int(d.group(1)) if d else None}
    return out


def periodo_de(d):
    """Periodo de horas (clave YYYY-MM del mes en que empieza): del día 12 al 11 del mes siguiente."""
    if d.day >= DIA_CORTE_HORAS: return f"{d.year}-{d.month:02d}"
    y, m = (d.year - 1, 12) if d.month == 1 else (d.year, d.month - 1)
    return f"{y}-{m:02d}"


def parse_horas_xlsx(path):
    """Suma las filas diarias de cada pestaña «<Mes> <aa> <Persona>» por periodo 12→11."""
    import openpyxl
    from datetime import timedelta, time as dtime
    wb = openpyxl.load_workbook(path, data_only=True)
    out = {}
    for ws in wb.worksheets:
        filas = ws.iter_rows(values_only=True)
        cab = next(filas, None)
        m = re.match(r"Registro diario de (\w+),", str((cab or [None])[0] or ""))
        # si alguien borra el título de la pestaña, la persona sale del nombre de la pestaña («Nov 26 Florencia»)
        t = re.match(r"^\w{3} \d{2} (\w+)$", ws.title.strip())
        persona = m.group(1) if m else (t.group(1) if t and t.group(1) in EQUIPO else None)
        if not persona: continue
        for r in filas:
            if not r or not isinstance(r[0], datetime) or len(r) < 7: continue
            h = r[6]
            if isinstance(h, timedelta): h = h.total_seconds() / 3600
            elif isinstance(h, dtime): h = h.hour + h.minute / 60 + h.second / 3600
            elif isinstance(h, (int, float)): h = float(h) * 24 if h < 1 else float(h)   # fracción de día de Excel
            else: continue
            if h <= 0: continue
            x = out.setdefault(periodo_de(r[0].date()), {}).setdefault(persona, {"horas": 0.0, "dias": 0})
            x["horas"] += h; x["dias"] += 1
    for per in out.values():
        for x in per.values(): x["horas"] = round(x["horas"], 4)
    return out


def parse_carritos(txt):
    """[(carrito, pedido, entregado)] de la pestaña Carritos recuperados."""
    i = txt.find("Carritos recuperados")
    if i < 0: return []
    sec = txt[i:]
    j = sec.find("Sheet Name:", 30)
    sec = sec[:j] if j > 0 else sec
    sec = sec.split("Table Columns")[0]
    out, vistos = [], set()
    for linea in sec.splitlines():
        m = re.search(r"#?\\?#?(D\d{3,})", linea)
        if not m or m.group(1) in vistos: continue
        vistos.add(m.group(1))
        p = re.search(r"#\s*(\d{4,})", linea.replace("\\", ""))
        out.append((m.group(1), p.group(1) if p else "", "ENTREGADO" in linea.upper()))
    return out


def tramo(v, tramos):
    if v is None: return 0.0
    for lim, pct in tramos:
        if v >= lim - 1e-9: return pct
    return 0.0


def beeping_mes(filas, mes):
    t = {k: 0.0 for k in ("generados", "confirmados", "entregados", "ingresos", "costes", "inversion")}
    for r in filas:
        if str(r.get("fecha", "")).startswith(mes):
            for k in t: t[k] += num(r.get(k)) if isinstance(r.get(k), str) else float(r.get(k) or 0)
    t["beneficio"] = t["ingresos"] - t["costes"] - t["inversion"]
    t["pConf"] = t["confirmados"] / t["generados"] if t["generados"] else None
    t["pEnt"] = t["entregados"] / t["confirmados"] if t["confirmados"] else None
    return t


def mes_siguiente(mes, dia):
    y, m = map(int, mes.split("-"))
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return date(y, m, dia).isoformat()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    horas = parse_horas_xlsx(args[0]) if args[0].lower().endswith(".xlsx") else parse_horas(open(args[0], encoding="utf-8").read())
    carritos = parse_carritos(open(args[1], encoding="utf-8").read()) if len(args) > 1 else []
    hoy = datetime.now(ZoneInfo("Europe/Madrid")).date()
    prev = get("crm:sistema:nomina") or {}
    mapa = prev.get("carritos", {})
    for c, ped, ent in carritos:
        r = mapa.get(c, {})
        r["pedido"] = ped or r.get("pedido", "")
        if ent and not r.get("entregado"): r["entregado"] = hoy.isoformat()
        if not ent and r.get("entregado") and not r.get("pagado"): r.pop("entregado")   # se desmarcó en el Sheet
        mapa[c] = r
    snap = get("crm:sistema:beeping") or {}
    filas = snap.get("filas", [])
    meses_set = {k for k, v in horas.items() if any(p.get("horas") for p in v.values())}
    meses_set |= {r["entregado"][:7] for r in mapa.values() if r.get("entregado")}
    meses = {}
    for mes in sorted(meses_set):
        hm = horas.get(mes, {})
        b = beeping_mes(filas, mes)
        n_carr = sum(1 for r in mapa.values() if (r.get("entregado") or "").startswith(mes))
        pc, pe = tramo(b["pConf"], TRAMOS_CONF), tramo(b["pEnt"], TRAMOS_ENT)
        bote = max(b["beneficio"], 0) * (pc + pe)
        fin = date.fromisoformat(mes_siguiente(mes, 1))
        per = {}
        for p in EQUIPO:
            h = (hm.get(p) or {}).get("horas", 0.0)
            per[p] = {"horas": h, "dias": (hm.get(p) or {}).get("dias") if (hm.get(p) or {}).get("dias") is not None else ((prev.get("meses", {}).get(mes, {}).get("personas", {}).get(p) or {}).get("dias")), "pagoHoras": round(h * PRECIO_HORA, 2),
                      "carritos": round(n_carr * PRECIO_CARRITO / len(EQUIPO), 2), "bonus": round(bote / len(EQUIPO), 2)}
            per[p]["total"] = round(per[p]["pagoHoras"] + per[p]["carritos"] + per[p]["bonus"], 2)
        meses[mes] = {"personas": per, "carritosEntregados": n_carr,
                      "beeping": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in b.items()},
                      "pctConf": pc, "pctEnt": pe, "bote": round(bote, 2),
                      "provisional": hoy < date.fromisoformat(mes_siguiente(mes, DIA_PAGO_BONUS)),
                      "enCurso": hoy < fin,
                      "periodoHoras": {"desde": f"{mes}-{DIA_CORTE_HORAS:02d}", "hasta": mes_siguiente(mes, DIA_CORTE_HORAS - 1)},
                      "horasEnCurso": hoy <= date.fromisoformat(mes_siguiente(mes, DIA_CORTE_HORAS - 1)),
                      "pagoHorasFecha": mes_siguiente(mes, DIA_PAGO_HORAS), "pagoBonusFecha": mes_siguiente(mes, DIA_PAGO_BONUS)}
        # Pagos en Gastos (no se tocan si ya están marcados como pagados)
        y, mm = map(int, mes.split("-"))
        etiqueta = f"{NOMBRE_MES[mm]} {y}"
        y2, m2 = (y + 1, 1) if mm == 12 else (y, mm + 1)
        etq_h = f"{DIA_CORTE_HORAS} {NOMBRE_MES[mm][:3]}–{DIA_CORTE_HORAS - 1} {NOMBRE_MES[m2][:3]} {y2}"
        tot_h = round(sum(x["pagoHoras"] for x in per.values()), 2)
        tot_b = round(sum(x["carritos"] + x["bonus"] for x in per.values()), 2)
        pagos = [(f"nomina_horas_{mes}_{p}", f"{p} · horas {etq_h}", meses[mes]["pagoHorasFecha"], per[p]["pagoHoras"],
                  f"{int(per[p]['horas'])}:{round(per[p]['horas'] % 1 * 60):02d} h × {PRECIO_HORA:.2f} €") for p in EQUIPO]
        pagos.append((f"nomina_bonus_{mes}", f"Equipo logístico · bonus y carritos {etiqueta}", meses[mes]["pagoBonusFecha"], tot_b,
             " · ".join(f"{p} {per[p]['carritos'] + per[p]['bonus']:.2f} €" for p in EQUIPO) + f" · {n_carr} carritos entregados · bonus {int((pc + pe) * 100)} % del neto ({b['beneficio']:.2f} €) · confirmación "
             f"{(b['pConf'] or 0) * 100:.1f} % · entrega {(b['pEnt'] or 0) * 100:.1f} % · {'PROVISIONAL' if meses[mes]['provisional'] else 'definitivo'}"))
        # el antiguo pago conjunto de horas se retira si aún no se ha pagado
        viejo = get(f"crm:gastos:nomina_horas_{mes}")
        if viejo and not viejo.get("pagado") and not dry:
            urllib.request.urlopen(urllib.request.Request(URL + "?clave=eq." + urllib.parse.quote(f"crm:gastos:nomina_horas_{mes}"), method="DELETE", headers=H), timeout=30).read()
        for gid, concepto, fecha, importe, nota in pagos:
            g = get(f"crm:gastos:{gid}")
            if g and g.get("pagado"): continue
            if not g and importe <= 0: continue
            g = {**(g or {}), "id": gid, "concepto": concepto, "importe": importe, "categoria": "Colaboradores / nóminas",
                 "frecuencia": "Único", "fecha": fecha, "diaBase": int(fecha[8:]), "metodo": (g or {}).get("metodo", "Transferencia"),
                 "avisoDias": (g or {}).get("avisoDias", 4), "activo": "Sí", "notas": nota, "auto": "nomina",
                 "_upd": datetime.now(timezone.utc).isoformat(), "_por": "Agente nómina"}
            put(f"crm:gastos:{gid}", g, dry)
    valor = {"id": "nomina", "fecha": datetime.now(timezone.utc).isoformat(), "carritos": mapa, "meses": meses,
             "beepingHasta": filas[-1]["fecha"] if filas else None, "beepingFecha": snap.get("fecha"),
             "reglas": {"precioHora": PRECIO_HORA, "precioCarrito": PRECIO_CARRITO, "diaPagoHoras": DIA_PAGO_HORAS,
                        "diaPagoBonus": DIA_PAGO_BONUS, "diaCorteHoras": DIA_CORTE_HORAS, "tramosConf": TRAMOS_CONF, "tramosEnt": TRAMOS_ENT}}
    put("crm:sistema:nomina", valor, dry)
    print(json.dumps({"ok": True, "meses": {m: {p: v["total"] for p, v in x["personas"].items()} for m, x in meses.items()},
                      "carritos": len(mapa), "dry": dry}, ensure_ascii=False))


if __name__ == "__main__":
    main()
