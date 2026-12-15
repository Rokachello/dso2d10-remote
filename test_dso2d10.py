"""
Testni skript za Hantek DSO2D10 (serija DSO2000) prek USB / SCPI.

Kaj naredi:
  1. Poišče osciloskop in prebere *IDN? (model, serijska, verzija).
  2. Prebere vse nastavitve (samo branje, nič ne spremeni).
  3. Preizkusi nastavljanje: spremeni vrednost, prebere nazaj, vrne staro.
  4. Preizkusi gumbe RUN/STOP, SINGLE, AUTO, FORCE (vpraša te, kaj se je zgodilo).
  5. Prebere signal (:WAVeform:DATA:ALL?), shrani surove podatke in CSV
     ter izmeri, koliko slik na sekundo zmore prenos pri 4K točkah.
  6. Vse zapiše v datoteko rezultati_<čas>.txt, ki mi jo pošlješ nazaj.

Namestitev (enkrat):
  pip install pyvisa pyvisa-py pyusb libusb-package
  in Keysight IO Libraries Suite (priporočeno na Windows) ALI gonilnik WinUSB.

Zagon:
  python test_dso2d10.py              # vse korake
  python test_dso2d10.py --brez-akcij # preskoči korak 4 (ne pritiska gumbov)

Pred zagonom: na CH1 priklopi sondo na kalibracijski izhod (kvadrat 1 kHz)
ali na izhod generatorja, da ima osciloskop kaj meriti.
"""

import argparse
import datetime as dt
import os
import struct
import sys
import time

try:
    import pyvisa
except ImportError:
    print("Manjka pyvisa. Namesti: pip install pyvisa pyvisa-py pyusb libusb-package")
    sys.exit(1)

TIMEOUT_MS = 3000
VID = 0x049F  # Hantek DSO2000 se javi kot 049f:505e

log_lines = []


def log(msg=""):
    print(msg)
    log_lines.append(str(msg))


# ---------------------------------------------------------------- povezava
def odpri():
    kandidati = []
    for backend in ("", "@py"):
        try:
            rm = pyvisa.ResourceManager(backend)
            viri = rm.list_resources()
        except Exception as e:  # noqa: BLE001
            log(f"  VISA '{backend or 'privzeti'}' ni na voljo: {e}")
            continue
        log(f"  VISA '{backend or 'privzeti'}': {viri}")
        for r in viri:
            if r.upper().startswith("USB") and ("0X049F" in r.upper() or "1183" in r):
                kandidati.append((rm, r))
        if kandidati:
            break
    if not kandidati:
        log("\nOsciloskopa ne najdem. Preveri:")
        log("  - USB kabel v zadnji priključek (USB Device), raje USB 2.0 vrata")
        log("  - USB ključek odstranjen s sprednje strani")
        log("  - nameščen Keysight IO Libraries Suite ali WinUSB gonilnik")
        sys.exit(2)
    rm, r = kandidati[0]
    log(f"  Odpiram: {r}")
    inst = rm.open_resource(r)
    inst.timeout = TIMEOUT_MS
    inst.read_termination = "\n"
    inst.write_termination = "\n"
    return inst


def q(inst, cmd):
    """Poizvedba; vrne niz ali None, če ukaz ne deluje."""
    try:
        return inst.query(cmd).strip()
    except Exception as e:  # noqa: BLE001
        try:
            inst.clear()
        except Exception:  # noqa: BLE001
            pass
        return None if "timeout" in str(e).lower() else f"NAPAKA: {e}"


def w(inst, cmd):
    try:
        inst.write(cmd)
        time.sleep(0.15)
        return True
    except Exception as e:  # noqa: BLE001
        log(f"    pisanje '{cmd}' ni uspelo: {e}")
        return False


# ---------------------------------------------------------------- 2. branje
POIZVEDBE = [
    "*IDN?",
    ":CHANnel1:DISPlay?", ":CHANnel1:SCALe?", ":CHANnel1:OFFSet?", ":CHANnel1:COUPling?",
    ":CHANnel1:PROBe?", ":CHANnel1:BWLimit?", ":CHANnel1:INVert?", ":CHANnel1:VERNier?",
    ":CHANnel2:DISPlay?", ":CHANnel2:SCALe?", ":CHANnel2:OFFSet?", ":CHANnel2:COUPling?",
    ":CHANnel2:PROBe?",
    ":TIMebase:SCALe?", ":TIMebase:POSition?", ":TIMebase:RANGe?", ":TIMebase:MODE?",
    ":TIMebase:WINDow:ENABle?",
    ":ACQuire:POINts?", ":ACQuire:TYPE?", ":ACQuire:SRATe?", ":ACQuire:COUNt?",
    ":TRIGger:MODE?", ":TRIGger:SWEep?", ":TRIGger:STATus?", ":TRIGger:HOLDoff?",
    ":TRIGger:EDGe:SOURce?", ":TRIGger:EDGe:SLOPe?", ":TRIGger:EDGe:LEVel?",
    ":MATH:DISPlay?", ":MATH:OPERator?",
    ":DISPlay:TYPE?", ":DISPlay:GRID?",
    ":CURSor:MODE?",
    ":MEASure:ENABle?", ":MEASure:SOURce?",
    ":DDS:SWITch?", ":DDS:TYPE?", ":DDS:FREQ?", ":DDS:AMP?", ":DDS:OFFSet?", ":DDS:DUTY?",
    ":DDS:BURSt:SWITch?",
    ":SYSTem:GAM?", ":SYSTem:RAM?", ":SYSTem:LOCKed?",
    ":SYSTem:ERRor?", ":RUNing?", ":RUNning?",
]
MERITVE = ["FREQuency", "PERiod", "VPP", "VMAX", "VMIN", "VAVG", "VRMS", "PDUTy", "RTIMe"]


def korak_branje(inst):
    log("\n=== 2. Branje nastavitev (nič se ne spremeni) ===")
    rez = {}
    for c in POIZVEDBE:
        t0 = time.perf_counter()
        v = q(inst, c)
        ms = (time.perf_counter() - t0) * 1000
        rez[c] = v
        oznaka = "OK " if v and not v.startswith("NAPAKA") else "-- "
        log(f"  {oznaka}{c:32s} -> {v!r}  ({ms:.0f} ms)")
    log("\n  Meritve na CH1:")
    for m in MERITVE:
        v = q(inst, f":MEASure:CHANnel1:ITEM? {m}")
        log(f"    {m:10s} -> {v!r}")
    s = q(inst, ":SETUp:ALL?")
    log(f"\n  :SETUp:ALL? -> {s!r}")
    return rez


# ---------------------------------------------------------------- 3. nastavljanje
TESTI_NASTAVITEV = [
    # (ukaz, testna vrednost)
    (":TIMebase:SCALe", "0.0002"),
    (":TIMebase:POSition", "0.0001"),
    (":CHANnel1:SCALe", "2"),
    (":CHANnel1:OFFSet", "0.5"),
    (":CHANnel1:COUPling", "AC"),
    (":TRIGger:EDGe:LEVel", "0.3"),
    (":TRIGger:EDGe:SLOPe", "FALLing"),
    (":TRIGger:SWEep", "NORMal"),
    (":ACQuire:TYPE", "PEAK"),
    (":ACQuire:POINts", "40000"),
    (":DISPlay:TYPE", "DOTS"),
    (":DDS:FREQ", "2000"),
    (":DDS:AMP", "1.5"),
]


def korak_nastavljanje(inst):
    log("\n=== 3. Nastavljanje (spremeni, preberi, vrni nazaj) ===")
    for cmd, val in TESTI_NASTAVITEV:
        staro = q(inst, cmd + "?")
        if staro is None or staro.startswith("NAPAKA"):
            log(f"  -- {cmd:24s} poizvedba ne deluje ({staro!r}), preskočim")
            continue
        t0 = time.perf_counter()
        w(inst, f"{cmd} {val}")
        novo = q(inst, cmd + "?")
        ms = (time.perf_counter() - t0) * 1000
        w(inst, f"{cmd} {staro}")
        nazaj = q(inst, cmd + "?")
        ok = novo is not None and novo != staro
        log(f"  {'OK ' if ok else '?? '}{cmd:24s} staro={staro!r} -> nastavil {val} -> "
            f"prebral {novo!r} ({ms:.0f} ms) -> vrnjeno {nazaj!r}")


# ---------------------------------------------------------------- 4. akcije
AKCIJE = [
    (":RUNing OFF", "Ali se je osciloskop USTAVIL (STOP)?"),
    (":RUNing ON", "Ali spet TEČE (RUN)?"),
    (":RUNning STOP", "Ali se je ustavil (STOP)?"),
    (":RUNning RUN", "Ali spet teče (RUN)?"),
    (":SINGle", "Ali je prešel v SINGLE (čaka na en prožilni dogodek)?"),
    (":TRIGger:FORCe", "Ali je izvedel prisilni zajem (FORCE)?"),
    (":RUNing ON", "Ali spet teče (RUN)? (le vrnitev, odgovori karkoli)"),
    (":AUToscale", "Ali je izvedel AUTO SET (počakaj ~3 s)?"),
    (":AUToset", "Ali je izvedel AUTO SET (druga oblika ukaza)?"),
]


def korak_akcije(inst):
    log("\n=== 4. Gumbi (opazuj osciloskop in odgovori d/n) ===")
    for cmd, vprasanje in AKCIJE:
        input(f"\n  Pritisni Enter, da pošljem {cmd} ...")
        w(inst, cmd)
        time.sleep(1.0 if "AUT" not in cmd else 3.5)
        odg = input(f"  {vprasanje} [d/n]: ").strip().lower()
        log(f"  {cmd:20s} -> {'DELUJE' if odg.startswith('d') else 'ne deluje'}")
        err = q(inst, ":SYSTem:ERRor?")
        if err:
            log(f"      :SYSTem:ERRor? -> {err!r}")


# ---------------------------------------------------------------- 5. signal
def preberi_odgovor(inst):
    inst.write(":WAVeform:DATA:ALL?")
    return inst.read_raw()


def razcleni_glavo(r):
    """Glava po priročniku DSO2000 / DSO2D20 (128 bajtov)."""
    g = {}
    g["paket"] = int(r[2:11])
    g["skupaj"] = int(r[11:20])
    g["poslano"] = int(r[20:29])
    if len(r) >= 128:
        g["tece"] = chr(r[29])
        g["prozen"] = chr(r[30])
        g["offset_uV"] = [struct.unpack("<i", r[31 + 4 * i:35 + 4 * i])[0] for i in range(4)]
        g["V_div"] = [r[47 + 7 * i:54 + 7 * i].decode(errors="replace").strip("\x00 ") for i in range(4)]
        g["kanali"] = r[75:79].decode(errors="replace")
        g["vzorcenje"] = r[79:88].decode(errors="replace").strip("\x00 ")
        g["mnozitelj"] = r[88:94].decode(errors="replace").strip("\x00 ")
    return g


def zajem(inst, shrani=None):
    """Prebere en celoten zajem. Vrne (glava, podatki, seznam dolžin odgovorov)."""
    prvi = preberi_odgovor(inst)
    dolzine = [len(prvi)]
    if not prvi.startswith(b"#9"):
        raise RuntimeError(f"Nepričakovan začetek odgovora: {prvi[:40]!r}")
    g = razcleni_glavo(prvi)
    if shrani:
        open(shrani + "_odgovor1.bin", "wb").write(prvi)
    podatki = bytearray(prvi[128:]) if len(prvi) > 128 else bytearray()
    skupaj = g["skupaj"]
    n = 1
    while len(podatki) < skupaj and n < 5000:
        r = preberi_odgovor(inst)
        n += 1
        dolzine.append(len(r))
        if shrani and n == 2:
            open(shrani + "_odgovor2.bin", "wb").write(r)
        if not r.startswith(b"#9") or len(r) <= 29:
            break
        podatki += r[29:]
    return g, bytes(podatki), dolzine


def korak_signal(inst, mapa):
    log("\n=== 5. Branje signala ===")
    pred = q(inst, ":ACQuire:POINts?")
    log(f"  Trenutna globina pomnilnika: {pred}")
    osnova = os.path.join(mapa, "signal")
    try:
        t0 = time.perf_counter()
        g, d, dolzine = zajem(inst, shrani=osnova)
        ms = (time.perf_counter() - t0) * 1000
    except Exception as e:  # noqa: BLE001
        log(f"  Branje signala NI USPELO: {e}")
        return
    log(f"  Glava: {g}")
    log(f"  Prejel {len(d)} bajtov v {len(dolzine)} odgovorih, {ms:.0f} ms")
    log(f"  Dolžine odgovorov (prvih 10): {dolzine[:10]}")
    if d:
        u = list(d[:4000])
        s = [b - 256 if b > 127 else b for b in u]
        log(f"  Surovo (unsigned) min/max/povp: {min(u)}/{max(u)}/{sum(u)/len(u):.1f}")
        log(f"  Surovo (signed)   min/max/povp: {min(s)}/{max(s)}/{sum(s)/len(s):.1f}")
        log(f"  Prvih 40 bajtov: {list(d[:40])}")
        with open(osnova + ".csv", "w", encoding="utf-8") as f:
            f.write("indeks;surovo_unsigned;surovo_signed\n")
            for i, b in enumerate(d):
                f.write(f"{i};{b};{b - 256 if b > 127 else b}\n")
        log(f"  Shranjeno: {osnova}.csv (+ _odgovor1.bin, _odgovor2.bin)")
    vpp = q(inst, ":MEASure:CHANnel1:ITEM? VPP")
    log(f"  Za primerjavo osciloskop meri CH1 VPP = {vpp!r}")

    # hitrost pri različnih globinah
    log("\n  Hitrost prenosa (5 zaporednih zajemov):")
    for tocke in ("4000", "40000"):
        if not w(inst, f":ACQuire:POINts {tocke}"):
            continue
        time.sleep(0.5)
        casi = []
        for _ in range(5):
            t0 = time.perf_counter()
            try:
                _, dd, dl = zajem(inst)
            except Exception as e:  # noqa: BLE001
                log(f"    {tocke}: napaka {e}")
                break
            casi.append(time.perf_counter() - t0)
        if casi:
            povp = sum(casi) / len(casi)
            log(f"    {tocke:>6s} točk: {povp*1000:7.0f} ms na zajem = {1/povp:5.1f} slik/s "
                f"({len(dd)} B, {len(dl)} odgovorov)")
    if pred:
        w(inst, f":ACQuire:POINts {pred}")

    # samo meritve, brez signala
    t0 = time.perf_counter()
    for _ in range(10):
        q(inst, ":MEASure:CHANnel1:ITEM? FREQuency")
    log(f"  Ena poizvedba meritve traja povprečno {(time.perf_counter()-t0)*100:.0f} ms")


# ---------------------------------------------------------------- glavni del
def main():
    p = argparse.ArgumentParser()
    p.add_argument("--brez-akcij", action="store_true", help="ne preizkušaj RUN/STOP/AUTO")
    a = p.parse_args()

    mapa = os.path.dirname(os.path.abspath(__file__))
    log(f"Test Hantek DSO2D10, {dt.datetime.now():%Y-%m-%d %H:%M}")
    log(f"Python {sys.version.split()[0]}, pyvisa {pyvisa.__version__}")
    log("\n=== 1. Povezava ===")
    inst = odpri()
    log(f"  *IDN? -> {q(inst, '*IDN?')!r}")

    try:
        korak_branje(inst)
        korak_nastavljanje(inst)
        if not a.brez_akcij:
            korak_akcije(inst)
        korak_signal(inst, mapa)
    except KeyboardInterrupt:
        log("\nPrekinjeno.")
    finally:
        ime = os.path.join(mapa, f"rezultati_{dt.datetime.now():%Y%m%d_%H%M}.txt")
        with open(ime, "w", encoding="utf-8") as f:
            f.write("\n".join(log_lines))
        print(f"\nRezultati zapisani v: {ime}")
        try:
            inst.close()
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
