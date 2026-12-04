# File Searcher

Česká desktopová aplikace pro vyhledávání souborů ve zvolené složce a jejích
podsložkách. Používá Python a Tkinter a nepotřebuje žádné balíčky z pipu.

## Spuštění ve Windows

Otevřete poslední úspěšný běh v [GitHub Actions](https://github.com/TomaByteCode/FileSearcher/actions/workflows/windows.yml).
V sekci **Artifacts** stáhněte **FileSearcher-Windows-x64**, rozbalte ZIP
a otevřete `FileSearcher.exe` dvojklikem. Aplikace je určená pro 64bitové
Windows a Python je součástí souboru.

## Spuštění ze zdrojového kódu

Potřebujete Python 3.9 nebo novější. Otevřete terminál ve složce projektu.

**Windows** (v instalátoru Pythonu ponechte součást Tcl/Tk)

```powershell
py -3 file_searcher.py
```

**Linux**

```bash
python3 file_searcher.py
```

Pokud na Ubuntu nebo Linux Mint chybí Tkinter nebo program pro otevírání
souborů z tabulky, doinstalujte je příkazem `sudo apt install python3-tk xdg-utils`.

## Vyhledávání

1. Klikněte na **Vybrat složku**.
2. Do pole **Název / vzor** zadejte část názvu (například `faktura`) nebo vzor
   (například `*.pdf` či `snímek_??.png`). Pole **Přípona** přijímá například
   `png`, `.png` i `*.png`. Pokud vyplníte obě pole, soubor musí splnit obě
   podmínky. Prázdná pole zobrazí všechny soubory.
3. Klikněte na **Hledat**. Na velikosti písmen nezáleží. Tabulka průběžně
   zobrazuje název, velikost, příponu a úplnou cestu. Stavový řádek ukazuje
   počet nalezených souborů, čas hledání a případný počet chyb při čtení.
4. Výsledek otevřete dvojklikem ve výchozí aplikaci. Tlačítko **Zastavit**
   ukončí procházení a ponechá dosavadní výsledky.

Aplikace přeskakuje nepřístupné položky a pokračuje v hledání. Symbolické
odkazy a adresářové junctions na Windows přeskakuje, aby se vyhnula cyklům.

## Jak kód funguje

`scan_files` prochází složky v pracovním vlákně a ukládá výsledky do fronty.
Tkinter je z fronty vybírá po dávkách v hlavním vlákně. Tlačítko **Zastavit**
signalizuje ukončení přes `threading.Event`.

## Testy

```bash
python -m unittest -v
```

Podle systému použijte případně `py -3 -m unittest -v` nebo
`python3 -m unittest -v`.

## Sestavení pro Windows

GitHub Actions spouští testy, sestavuje `FileSearcher.exe` a ověřuje, že aplikace
otevře okno. Soubor z úspěšného sestavení najdete v sekci **Artifacts** pod
názvem **FileSearcher-Windows-x64**.

Pro místní sestavení spusťte ve Windows:

```powershell
py -3 -m pip install PyInstaller==6.19.0
py -3 -m PyInstaller --onefile --windowed --name FileSearcher file_searcher.py
```

Výsledný soubor bude v `dist/FileSearcher.exe`.
