# MobilePOS

Mobile shop ke liye offline POS. Internet ki zaroorat nahi.

## Windows par download
1. [MobilePOS.exe download karein](https://github.com/chayyan2007-commits/mobile-pos/releases/latest/download/MobilePOS.exe) (Windows 10/11, 64-bit).
2. File par double click karein. Install ki zaroorat nahi.
3. Windows "Windows protected your PC" dikhaye to **More info > Run anyway** karein. Yeh is liye aata hai ke exe par paid signature nahi.

## Linux par chalana

    python -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python main.py

Pehli dafa owner ka naam aur PIN banana hoga. **PIN yaad rakhein, wapas nahi mil sakta.**

## Istemal
1. **Inventory > New product**: naam, price waghera. Phone ho to "Track each unit by IMEI" tick karein.
2. **Inventory > Add stock**: quantity, ya phones ke IMEI (har line par aik).
3. **Sale**: product ke tile par click, phir "Charge" (F9), cash likhein aur "Complete sale".
4. **Sales History**: ghalat bill cancel karein, stock wapas aa jayega.
5. **Reports**: Summary, Compare, Expenses.
6. **Settings**: salesman banayein, backup lein.

Salesman ko sirf Sale tab dikhta hai.

## Naya version nikalna
Naya tag push karein. GitHub khud exe bana kar Releases mein rakh deta hai:

    git tag v1.0.1
    git push origin main v1.0.1

## Windows exe khud banana
1. Windows 10/11 (64-bit) PC par python.org se Python install karein ("Add to PATH" tick karein).
2. Yeh folder wahan copy karein (`.venv` ke baghair).
3. `build.bat` par double click karein (internet chahiye, sirf build ke waqt).
4. `dist\MobilePOS.exe` dukaan ke PC par copy karein.

## Hisaab ke usool
- **Gross profit** = sale - cost (discount nikal kar). **Net profit** = gross profit - kharche - kharab/gum stock.
- Salesman cost se kam par nahi bech sakta. Owner bech sakta hai, lekin warning aati hai.
- Cancel kiya hua bill usi din ki sale se nikal jata hai jis din wo bana tha.
- IMEI 15 digits ka hona chahiye.

## Data aur backup
- Windows: `%LOCALAPPDATA%\jz mobile shop`; Linux: `~/.local/share/jz mobile shop` (naam `pos/__init__.py` ke `APP_NAME` se aata hai; ise badalne se app naya khali data shuru karti hai)
- Rozana backup usi PC par hota hai. PC kharab ho sakta hai, is liye **haftay mein kam az kam aik dafa USB par backup lein**.
- Database encrypted nahi: jis ke paas PC ka access ho wo file parh sakta hai. Dukaan ke PC par Windows password rakhein.

## Tests

    .venv/bin/python -m pytest -q
