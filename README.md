# dso2d10-remote

Upravljanje osciloskopa Hantek DSO2D10 (serija DSO2000) z računalnika prek USB/SCPI, z vmesnikom v podobi sprednje plošče, za prikaz meritev na projektorju pri pouku.

> **English:** Control a Hantek DSO2D10 / DSO2000-series oscilloscope from a PC over USB (SCPI), with a front-panel-style web UI for showing live measurements on a projector. Early stage: the UI currently runs on a simulated signal, and `test_dso2d10.py` probes which SCPI commands your firmware supports. The UI is available in Slovenian and English (SI/EN switch in the top right corner). Documentation is in Slovenian; issues in English are welcome.

**Stanje:** zgodnji osnutek. Vmesnik deluje s simuliranim signalom, povezava s pravim osciloskopom še ni narejena.

## Datoteke
- `osciloskop.html` – osnutek vmesnika v podobi plošče DSO2D10. Signal je zaenkrat simuliran (CH1 = generator, CH2 = izbira v glavi strani). Odpri ga v brskalniku. Jezik (SI/EN) izbereš desno zgoraj.
- `test_dso2d10.py` – testni skript za pravi osciloskop prek USB (SCPI). Izpiše, kateri ukazi delujejo, in izmeri hitrost prenosa.

## Zagon testa
1. Namesti [Keysight IO Libraries Suite](https://www.keysight.com/find/iosuite) (na forumu EEVblog jo priporočajo za DSO2000 na Windows).
2. `pip install pyvisa pyvisa-py pyusb libusb-package`
3. Osciloskop priklopi z zadnjim USB-B na USB 2.0 vrata, s sprednje strani odstrani USB ključek, sondo CH1 priklopi na kalibracijski izhod.
4. `python test_dso2d10.py` (z `--brez-akcij` preskočiš preizkus gumbov RUN/STOP/AUTO).
5. Pošlji nastalo datoteko `rezultati_*.txt`.

## Kaj pravita priročnika (DSO2000 SCPI, DSO2D20 Programming Guide)
- Podprto: kanali, časovna baza, zajem, prožilec (vse vrste), matematika/FFT, prikaz, kurzorji, meritve (`:MEASure:CHANnel1:ITEM? VPP` ...), generator `:DDS:*` (vključno z AM/FM in burst), `:SETUp:ALL?`.
- `:RUNing`, `:SINGle`, `:AUToscale` so opisani le v novejšem priročniku za DSO2D20. Za DSO2D10 je treba preveriti, ali delujejo.
- Signal: `:WAVeform:DATA:ALL?` vrne glavo `#9…` (128 bajtov) in nato pakete po približno 4 KB, 1 bajt na točko.

## Hitrejši prenos
- **Brez posega:** za sliko v živo nastavi globino pomnilnika na 4K (`:ACQuire:POINts 4000`). Na zaslonu je okoli 800 pik, več točk ni treba prenašati. Test bo izmeril dejansko število slik na sekundo.
- **Poseg v firmware** ([hantek-dso2000-quick-fetch](https://github.com/phmarek/hantek-dso2000-quick-fetch)): po avtorjevih navedbah približno 20-krat hitrejši prenos velikih zajemov (4M točk). Zahteva root dostop prek modov z EEVbloga in deluje le na firmwaru iz let 2022/2023. Obstaja tveganje, da osciloskop odpove ("brick"). Za predavanja v živo ne prinese bistvene prednosti.
