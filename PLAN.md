# Mobile Shop POS: Plan

## Context
Mobile shop ko aik **offline** POS chahiye: stock/inventory, sale (stock khud kam ho), aur reports (sales, profit, top products, comparison). Aap CachyOS (Linux) par ho, aakhir mein Windows ke liye `.exe` chahiye. Website nahi, printing abhi nahi.

## Technology
| Cheez | Choice | Kyun |
|---|---|---|
| Language | Python | Tez development, aasan tabdeeli. Rust ki zaroorat nahi |
| Screen (UI) | PySide6 (Qt 6) | PyQt6 jaisa hi hai, lekin license (LGPL) dukaan ko dene ke liye aasan |
| Database | SQLite | Aik file, koi server nahi, bijli jane par bhi mehfooz (transactions) |
| Charts | Apna simple bar chart (QPainter) | QtCharts ka license sakht (GPL) hai |
| Exe | PyInstaller | `POS-System.exe`; dukaan par Python install nahi karna parega |

## Tabs
1. **Sale**: product search ya category se select, cart, quantity, discount, payment (cash), "Sale complete". Phone ho to IMEI select karna lazmi. Stock se zyada bechna mumkin nahi.
2. **Inventory**: product add/edit (naam, brand, category, khareed price, sale price), naya stock aana (purchase), phones ke IMEI, kam stock ki warning.
3. **Sales History**: har bill, date filter, ghalat sale ko return/cancel karna (stock wapas, profit theek).
4. **Reports**:
   - Aaj / hafta / mahina / pichla mahina / apni date range
   - Total sale, profit, kitni cheezein bikin
   - Sab se zyada bikne wale products (aaj, mahina, koi bhi range)
   - Comparison: do periods saath saath (masalan is mahine vs pichla mahina)
   - Kharche (rent, bijli) add karke net profit
5. **Settings**: dukaan ka naam, users/PIN, backup aur restore.

## Hifazat (safety)
- Login PIN se: **Owner** sab dekhe; **Salesman** sirf sale kare, khareed price aur profit na dekhe. PIN hash ho kar save hoga.
- Rozana automatic backup, aur USB par manual backup.
- Sale aur stock aik hi transaction mein: ya dono save, ya koi nahi.
- Sale ke waqt ki price aur cost bill mein save hogi, taake baad mein price badalne se purana profit na badle.
- Paisa integer mein save hoga (rounding ki ghalti nahi).
- Data `.exe` se alag folder mein (Windows: `%LOCALAPPDATA%\MobilePOS`), taake naya exe lagane par data na ure.

## Files
```
PLAN.md            yeh plan (MD file)
main.py            app start
pos/db.py          tables: products, imeis, purchases, sales, sale_items, expenses, users
pos/services.py    sale, return, stock, report ka logic (UI se alag, test ho sake)
pos/ui/            login, sale, inventory, history, reports, settings
tests/             services ke tests
requirements.txt
build.bat          Windows par exe banane ke liye
```

## Kaam ki tarteeb
1. `PLAN.md` likhna; aapki Roman Urdu wali preference memory mein save karna.
2. `python -m venv .venv`, PySide6 aur pytest install (sirf development ke liye internet chahiye; app offline chalegi).
3. Database aur services, saath tests.
4. Sale aur Inventory tabs.
5. History, Reports, Settings, login, backup.
6. Testing, phir exe.

## Windows exe
Linux par PyInstaller seedha Windows exe **nahi** bana sakta. Tareeqa: project kisi Windows PC par copy karo, Python install karo, `build.bat` chalao, `dist\POS-System.exe` mil jayegi. Yeh sirf aik dafa karna hai. Dukaan ke PC par Windows 10 ya 11 (64-bit) hona chahiye. Agar Windows PC na ho to Wine ya GitHub Actions ka raasta baad mein dekh lenge.

## Abhi shamil nahi (baad mein add ho sakta hai)
Printing, barcode scanner setup, udhaar khata, repair jobs, used phones, Easyload/JazzCash, kai computers (LAN). Farz kiya hai: **aik PC**, currency **Rs**, screen ki zaban English.

## Verification
- `pytest`: sale se stock kam ho; stock se zyada sale fail ho; return se stock aur profit theek ho; date range aur comparison ke totals sahi hon.
- App CachyOS par chala kar poora flow: product add, sale, stock check, report, return, backup/restore.
- Windows par exe chala kar wohi flow, aur exe badalne ke baad data mojood ho.
