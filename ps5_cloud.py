import os
import time
import random
import requests
from datetime import datetime
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
CHAT_ID = os.environ["CHAT_ID"].strip()
IS_MANUAL_RUN = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

STORE_TARGETS = {
    "Public (Κονσόλες)": "https://www.public.gr/cat/gaming/playstation/consoles/ps5",
    "Public (Bundles)": "https://www.public.gr/search?q=playstation+5+bundle",
    "Κωτσόβολος (Κονσόλες)": "https://www.kotsovolos.gr/gaming-gadgets/playstation-5/konsola-ps5",
    "Κωτσόβολος (Bundles)": "https://www.kotsovolos.gr/SearchDisplay?searchTerm=playstation+5+bundle",
    "Πλαίσιο (Κονσόλες)": "https://www.plaisio.gr/gaming-zone/konsoles/playstation-5",
    "Πλαίσιο (Bundles)": "https://www.plaisio.gr/search?query=playstation%205%20bundle",
    "You.gr (Κονσόλες & Bundles)": "https://www.you.gr/gaming/konsoles/playstation-5",
    "Sony Center (Κονσόλες & Bundles)": "https://sonycenter.gr/product-category/gaming/consoles/",
    "Γερμανός (Κονσόλες & Bundles)": "https://www.germanos.gr/category/gaming/consoles/ps5-consoles/?categoryId=cat3940007",
    "Vodafone (Κονσόλες & Bundles)": "https://www.vodafone.gr/eshop/syskeues-axesouar/gaming/consoles/pl-01FXSE801YJXD1040NMW0100JW"
}

def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    try:
        requests.post(url, json=payload, timeout=15)
    except Exception as e:
        print(f"Σφάλμα αποστολής Telegram: {e}")

def check_store_cards(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(3500)

    body_text = page.inner_text("body").lower()
    if not any(w in body_text for w in ["playstation", "ps5", "sony", "gaming", "κονσολ"]):
        return "BLOCKED", []

    found_items = page.evaluate(r"""() => {
        const buyWords = ['προσθήκη στο καλάθι', 'προσθηκη στο καλαθι', 'αγόρασέ το', 'αγορασε το', 'άμεσα διαθέσιμο', 'αμεσα διαθεσιμο', 'διαθέσιμο για αποστολή', 'παράδοση στον χώρο σου'];
        const oosWords = ['εξαντλημένο', 'εξαντληθηκε', 'μη διαθέσιμο', 'ενημερώστε με', 'αναμένεται'];
        const results = [];
        const seen = new Set();

        const cards = document.querySelectorAll('article, li, [class*="product"], [class*="Product"], [class*="item"], [class*="card"]');
        for (const card of cards) {
            const txt = (card.innerText || '').trim();
            if (txt.length < 25 || txt.length > 850) continue;
            const low = txt.toLowerCase();

            if (!low.includes('ps5') && !low.includes('playstation 5') && !low.includes('playstation®5')) continue;

            const hasBuy = buyWords.some(w => low.includes(w));
            const isOos = oosWords.some(w => low.includes(w));
            if (!hasBuy || isOos) continue;

            const priceMatches = [...low.matchAll(/(\d{1,3}(?:\.\d{3})*,\d{2})\s*€/g)];
            const validPrices = priceMatches
                .map(m => parseFloat(m[1].replace('.', '').replace(',', '.')))
                .filter(p => p >= 370 && p <= 800);

            if (validPrices.length === 0) continue;

            const titleLine = txt.split('\n').map(s => s.trim()).find(s => s.toLowerCase().includes('ps5') || s.toLowerCase().includes('playstation')) || 'Sony PS5';
            const minPrice = Math.min(...validPrices);
            const key = titleLine.slice(0, 45) + '_' + minPrice;
            if (!seen.has(key)) {
                seen.add(key);
                results.push({ title: titleLine.slice(0, 85), price: minPrice });
            }
        }
        return results;
    }""")

    if found_items:
        return "AVAILABLE", found_items
    return "OOS", []

def monitor_once():
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] === Cloud Έλεγχος PS5 & Bundles (έως 800 €) ===")
    found_any = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            locale="el-GR"
        )
        page = context.new_page()

        for label, url in STORE_TARGETS.items():
            try:
                status, items = check_store_cards(page, url)
                if status == "AVAILABLE":
                    summary = "\n".join([f"• {it['title']} — <b>{it['price']:.2f} €</b>" for it in items[:4]])
                    print(f"🚨 {label}: ΔΙΑΘΕΣΙΜΟ!\n{summary}")
                    found_any.append((label, url, summary))
                elif status == "OOS":
                    print(f"❌ {label}: Εξαντλημένο")
                else:
                    print(f"⚠️ {label}: Προσωρινό μπλοκάρισμα / αργή φόρτωση")
            except Exception as e:
                print(f"⚠️ {label}: Σφάλμα ({str(e)[:40]}...)")
            time.sleep(random.uniform(1.0, 2.0))

        browser.close()

    if found_any:
        for label, url, summary in found_any:
            send_telegram(
                f"🚨 <b>ΒΡΕΘΗΚΕ PS5 ΣΤΟ {label.upper()}!</b>\n\n"
                f"{summary}\n\n"
                f"👉 <a href='{url}'>Άνοιγμα σελίδας αγοράς</a>"
            )
    elif IS_MANUAL_RUN:
        send_telegram("🟢 <b>GitHub Cloud Check:</b> Ο έλεγχος ολοκληρώθηκε κανονικά — δεν βρέθηκε διαθέσιμο PS5 έως 800 € αυτή τη στιγμή.")

if __name__ == "__main__":
    monitor_once()
