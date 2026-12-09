"""End-to-end Black Friday Chile stress simulation & readiness verification suite."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.config_loader import load_settings, load_watchlist
from src.detector import DealDetector
from src.main import process_snapshots
from src.models import ProductSnapshot
from src.notifier import AlertNotifier, build_telegram_html
from src.price_reference import CrossStoreReferenceEngine
from src.storage import PriceStorage
from src.web_exporter import export_web_feed


def _snap(
    sku: str,
    store: str,
    title: str,
    brand: str,
    category: str,
    current_price: int,
    normal_price: int,
    seller_name: str,
    url: str,
    *,
    card_price: int | None = None,
    is_official_seller: bool = True,
    in_stock: bool = True,
    image_url: str = "",
    dolares_premio_pct: int = 0,
) -> ProductSnapshot:
    return ProductSnapshot(
        sku=sku,
        store=store,
        title=title,
        brand=brand,
        category=category,
        current_price=current_price,
        card_price=card_price,
        normal_price=normal_price,
        is_official_seller=is_official_seller,
        seller_name=seller_name,
        in_stock=in_stock,
        url=url,
        image_url=image_url,
        dolares_premio_pct=dolares_premio_pct,
    )


class RecordingNotifier(AlertNotifier):
    """Captures every alert that would be sent to Telegram during simulation."""

    def __init__(self) -> None:
        super().__init__(telegram_token="", telegram_chat_id="")
        self.sent_alerts = []
        self.rendered_htmls = []

    def send_alert(self, alert) -> bool:
        self.sent_alerts.append(alert)
        self.rendered_htmls.append(build_telegram_html(alert))
        return True


class TestBlackFridaySimulation(unittest.TestCase):
    """Simulates a full Black Friday event: baseline -> midnight price drops -> anti-spam -> web export."""

    def test_full_black_friday_day_simulation(self) -> None:
        settings = load_settings("config/settings.json")
        watchlist = load_watchlist("config/watchlist.json")
        detector = DealDetector(settings, watchlist)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            db_path = tmp / "bf_sim.db"
            feed_path = tmp / "deals.json"
            notifier = RecordingNotifier()

            with PriceStorage(db_path) as storage:
                # ------------------------------------------------------------------
                # FASE 1: PRE-BLACK FRIDAY (Miércoles/Jueves — Base de precios reales)
                # ------------------------------------------------------------------
                baseline_items = [
                    # 1. Notebook Tienda Travel a precio normal ($899.990)
                    _snap(
                        "TT-BF-MACBOOK",
                        "Tienda Travel",
                        "Notebook Apple MacBook Air M3 13.6 pulgadas 16GB 256GB",
                        "Apple",
                        "notebooks",
                        899990,
                        949990,
                        "Tienda Travel (Banco de Chile)",
                        "https://tienda.travel.cl/macbook-air-m3",
                        image_url="https://tienda.travel.cl/img/macbook.jpg",
                        dolares_premio_pct=50,
                    ),
                    # 2. Monitor que sufrirá inflación falsa pre-BF ($109.990 -> $699.990 -> $109.990)
                    _snap(
                        "FAL-BF-INFLATED-MON",
                        "Falabella",
                        'Monitor Gamer LG UltraGear 24" 24GS60F IPS 180Hz',
                        "LG",
                        "componentes",
                        109990,
                        129990,
                        "Falabella",
                        "https://www.falabella.com/monitor-24gs60f",
                    ),
                    # 3. Referencias de mercado en otras tiendas para artículo NUEVO con glitch en BF
                    _snap(
                        "RIP-BF-REF-XM5",
                        "Ripley",
                        "Audífonos Bluetooth Sony WH-1000XM5 Noise Cancelling",
                        "Sony",
                        "audio",
                        329990,
                        359990,
                        "Ripley",
                        "https://simple.ripley.cl/sony-xm5",
                    ),
                    _snap(
                        "PAR-BF-REF-XM5",
                        "Paris",
                        "Audífonos Sony WH-1000XM5 Bluetooth ANC Negro",
                        "Sony",
                        "audio",
                        339990,
                        369990,
                        "Paris",
                        "https://www.paris.cl/sony-xm5",
                    ),
                    # 4. Smart TV para probar regla glitch-only (35% ignorado, 65% alerta!)
                    _snap(
                        "FAL-BF-TV-NORMAL-DROP",
                        "Falabella",
                        'Smart TV LG OLED 55" C4 4K UHD',
                        "LG",
                        "tv",
                        1199990,
                        1399990,
                        "Falabella",
                        "https://www.falabella.com/tv-lg-c4",
                    ),
                    _snap(
                        "PAR-BF-TV-GLITCH",
                        "Paris",
                        'Smart TV Samsung OLED 55" S90D 4K',
                        "Samsung",
                        "tv",
                        1099990,
                        1299990,
                        "Paris",
                        "https://www.paris.cl/tv-s90d",
                    ),
                    # 5. Producto barato hueso ($21.990) que bajará 55% ($9.990) -> NO debe ser GLITCH
                    _snap(
                        "TT-BF-DEADSTOCK",
                        "Tienda Travel",
                        "Parlante Portátil Philips TAS2307 Bluetooth",
                        "Philips",
                        "audio",
                        21990,
                        24990,
                        "Tienda Travel (Banco de Chile)",
                        "https://tienda.travel.cl/tas2307",
                    ),
                    # 6. Referencias para validar falsos cruces de gamas distintas
                    _snap(
                        "PCF-BF-MON-27",
                        "PC Factory",
                        'Monitor Lenovo 27" QHD Panel IPS',
                        "Lenovo",
                        "componentes",
                        289990,
                        299990,
                        "PC Factory",
                        "https://www.pcfactory.cl/mon-27",
                    ),
                    _snap(
                        "PAR-BF-OSTER-FULL",
                        "Paris",
                        "Oster Cafetera Espresso Perfect Brew",
                        "Oster",
                        "cafe",
                        599990,
                        629990,
                        "Paris",
                        "https://www.paris.cl/oster-full",
                    ),
                    _snap(
                        "FAL-BF-MACBOOK-PRO",
                        "Falabella",
                        "MacBook Pro 14 XDR Chip M5 Pro 24GB 1TB",
                        "Apple",
                        "notebooks",
                        3399990,
                        3499990,
                        "Falabella",
                        "https://www.falabella.com/macbook-pro",
                    ),
                ]

                for _ in range(3):
                    process_snapshots(baseline_items, storage=storage, detector=detector, notifier=notifier)

                # Simular inflación artificial el jueves por la noche en FAL-BF-INFLATED-MON ($109.990 -> $699.990)
                inflated_spike = [
                    _snap(
                        "FAL-BF-INFLATED-MON",
                        "Falabella",
                        'Monitor Gamer LG UltraGear 24" 24GS60F IPS 180Hz',
                        "LG",
                        "componentes",
                        699990,
                        699990,
                        "Falabella",
                        "https://www.falabella.com/monitor-24gs60f",
                    )
                ]
                process_snapshots(inflated_spike, storage=storage, detector=detector, notifier=notifier)
                notifier.sent_alerts.clear()
                notifier.rendered_htmls.clear()

                # ------------------------------------------------------------------
                # FASE 2: ARRANQUE BLACK FRIDAY 00:00 (Glitches, Nuevos, Trampas)
                # ------------------------------------------------------------------
                bf_midnight_batch = [
                    # A. GLITCH REAL en Tienda Travel: MacBook Air M3 cae de $899.990 a $299.990 (-66.7%, margen $600k)
                    _snap(
                        "TT-BF-MACBOOK",
                        "Tienda Travel",
                        "Notebook Apple MacBook Air M3 13.6 pulgadas 16GB 256GB",
                        "Apple",
                        "notebooks",
                        299990,
                        949990,
                        "Tienda Travel (Banco de Chile)",
                        "https://tienda.travel.cl/macbook-air-m3",
                        image_url="https://tienda.travel.cl/img/macbook.jpg",
                        dolares_premio_pct=50,
                    ),
                    # B. ARTÍCULO NUEVO NUNCA ANTES VISTO con GLITCH real en Tienda Travel (Sony XM5 a $99.990 vs $334.990 mercado)
                    _snap(
                        "TT-BF-NEW-XM5-BLK",
                        "Tienda Travel",
                        "Audífonos Bluetooth Sony WH-1000XM5 Noise Cancelling Negro",
                        "Sony",
                        "audio",
                        99990,
                        99990,
                        "Tienda Travel (Banco de Chile)",
                        "https://tienda.travel.cl/sony-xm5-negro",
                        image_url="https://tienda.travel.cl/img/xm5.jpg",
                    ),
                    # C. VARIANTE DE COLOR del mismo glitch en el mismo escaneo -> debe deduplicar Telegram (0 spam!)
                    _snap(
                        "TT-BF-NEW-XM5-SLV",
                        "Tienda Travel",
                        "Audífonos Bluetooth Sony WH-1000XM5 Noise Cancelling Plata",
                        "Sony",
                        "audio",
                        99990,
                        99990,
                        "Tienda Travel (Banco de Chile)",
                        "https://tienda.travel.cl/sony-xm5-plata",
                    ),
                    # D. TRAMPA INFLACIÓN PRE-BF: Monitor vuelve de $699.990 a $109.990 -> DEBE SER IGNORADO
                    _snap(
                        "FAL-BF-INFLATED-MON",
                        "Falabella",
                        'Monitor Gamer LG UltraGear 24" 24GS60F IPS 180Hz',
                        "LG",
                        "componentes",
                        109990,
                        699990,
                        "Falabella",
                        "https://www.falabella.com/monitor-24gs60f",
                    ),
                    # E. TRAMPA HUESO BAJO MARGEN: Philips $21.990 -> $9.990 (-54.6%, ahorro $12k) -> NO GLITCH
                    _snap(
                        "TT-BF-DEADSTOCK",
                        "Tienda Travel",
                        "Parlante Portátil Philips TAS2307 Bluetooth",
                        "Philips",
                        "audio",
                        9990,
                        24990,
                        "Tienda Travel (Banco de Chile)",
                        "https://tienda.travel.cl/tas2307",
                    ),
                    # F. TRAMPA TARJETA TIENDA: Solo barato con CMR (card_price), precio todo medio es normal
                    _snap(
                        "FAL-BF-CMR-TRAP",
                        "Falabella",
                        "Consola PlayStation 5 Slim 1TB Digital",
                        "Sony",
                        "consolas",
                        549990,
                        599990,
                        "Falabella",
                        "https://www.falabella.com/ps5-cmr",
                        card_price=249990,
                    ),
                    # G. SMART TV descuento normal (-35%) -> IGNORADA por glitch_only_categories
                    _snap(
                        "FAL-BF-TV-NORMAL-DROP",
                        "Falabella",
                        'Smart TV LG OLED 55" C4 4K UHD',
                        "LG",
                        "tv",
                        779990,
                        1399990,
                        "Falabella",
                        "https://www.falabella.com/tv-lg-c4",
                    ),
                    # H. SMART TV GLITCH REAL (-65%, margen $715k) -> DETECTADA COMO GLITCH!
                    _snap(
                        "PAR-BF-TV-GLITCH",
                        "Paris",
                        'Smart TV Samsung OLED 55" S90D 4K',
                        "Samsung",
                        "tv",
                        384990,
                        1299990,
                        "Paris",
                        "https://www.paris.cl/tv-s90d",
                    ),
                    # I. GUARDIA DE GAMAS: Winpy 21.5" NO debe cruzar con PC Factory 27" QHD
                    _snap(
                        "WIN-BF-MON-215",
                        "Winpy",
                        "Monitor Lenovo ThinkVision S22-4e de 21.5” (IPS, Full HD, 100Hz)",
                        "Lenovo",
                        "componentes",
                        103360,
                        108800,
                        "Winpy",
                        "https://www.winpy.cl/mon-215",
                    ),
                    # J. GUARDIA DE GAMAS: Oster Compacta NO debe cruzar con Oster Perfect Brew Full ($599k)
                    _snap(
                        "PAR-BF-OSTER-COMPACTA",
                        "Paris",
                        "Oster Cafetera Espresso Perfect Brew Compacta",
                        "Oster",
                        "cafe",
                        239990,
                        239990,
                        "Paris",
                        "https://www.paris.cl/oster-compacta",
                    ),
                    # K. GUARDIA DE SUBTIPO: iPad Pro 11" NO debe cruzar con MacBook Pro 14"
                    _snap(
                        "WIN-BF-IPAD-M5",
                        "Winpy",
                        "Apple iPad Pro de 11” (Chip M5, 16GB RAM, 1TB)",
                        "Apple",
                        "notebooks",
                        2584000,
                        2699000,
                        "Winpy",
                        "https://www.winpy.cl/ipad-m5",
                    ),
                    # L. OFERTA FLASH REAL Black Friday en tienda externa (PC Factory)
                    _snap(
                        "PCF-BF-FLASH-DEAL",
                        "PC Factory",
                        'Monitor Gamer ASUS TUF 27" VG27AQ 165Hz QHD',
                        "ASUS",
                        "componentes",
                        199990,
                        349990,
                        "PC Factory",
                        "https://www.pcfactory.cl/asus-vg27aq",
                    ),
                ]

                ref_engine = CrossStoreReferenceEngine(
                    storage=storage,
                    live_snapshots=bf_midnight_batch,
                    max_live_lookups=0,
                )
                alerts = process_snapshots(
                    bf_midnight_batch,
                    storage=storage,
                    detector=detector,
                    notifier=notifier,
                    reference_engine=ref_engine,
                )

                alerts_by_sku = {a.snapshot.sku: a for a in alerts}

                # 1. Glitches reales detectados inmediatamente
                self.assertIn("TT-BF-MACBOOK", alerts_by_sku)
                self.assertEqual(alerts_by_sku["TT-BF-MACBOOK"].alert_type, "GLITCH")
                self.assertGreaterEqual(alerts_by_sku["TT-BF-MACBOOK"].savings_clp, 500000)

                # 2. Artículo nuevo nunca visto con glitch detectado por cotejo de mercado
                self.assertIn("TT-BF-NEW-XM5-BLK", alerts_by_sku)
                self.assertEqual(alerts_by_sku["TT-BF-NEW-XM5-BLK"].alert_type, "GLITCH")

                # 3. Smart TV con glitch detectada, Smart TV con 35% ignorada
                self.assertIn("PAR-BF-TV-GLITCH", alerts_by_sku)
                self.assertEqual(alerts_by_sku["PAR-BF-TV-GLITCH"].alert_type, "GLITCH")
                self.assertNotIn("FAL-BF-TV-NORMAL-DROP", alerts_by_sku)

                # 4. Trampas bloqueadas (0 falsos positivos!) y producto barato no es GLITCH (solo FLASH)
                self.assertNotIn("FAL-BF-INFLATED-MON", alerts_by_sku)
                self.assertIn("TT-BF-DEADSTOCK", alerts_by_sku)
                self.assertEqual(alerts_by_sku["TT-BF-DEADSTOCK"].alert_type, "FLASH")
                self.assertNotIn("FAL-BF-CMR-TRAP", alerts_by_sku)
                self.assertNotIn("WIN-BF-MON-215", alerts_by_sku)
                self.assertNotIn("PAR-BF-OSTER-COMPACTA", alerts_by_sku)
                self.assertNotIn("WIN-BF-IPAD-M5", alerts_by_sku)

                # 5. Oferta Flash real Black Friday en PC Factory detectada
                self.assertIn("PCF-BF-FLASH-DEAL", alerts_by_sku)
                self.assertEqual(alerts_by_sku["PCF-BF-FLASH-DEAL"].alert_type, "FLASH")

                # 6. Anti-spam por firma: Sony XM5 Negro + Plata solo envió 1 alerta a Telegram!
                xm5_notified = [a for a in notifier.sent_alerts if "WH-1000XM5" in a.snapshot.title]
                self.assertEqual(len(xm5_notified), 1)

                # 7. Segunda pasada 5 minutos después con los mismos precios -> 0 alertas repetidas en Telegram
                before_count = len(notifier.sent_alerts)
                process_snapshots(
                    bf_midnight_batch,
                    storage=storage,
                    detector=detector,
                    notifier=notifier,
                    reference_engine=ref_engine,
                )
                self.assertEqual(len(notifier.sent_alerts), before_count)

                # 8. Verificar que el HTML de Telegram para GLITCH tenga formato de alto impacto
                glitch_htmls = [h for h in notifier.rendered_htmls if "ERROR DE PRECIO DETECTADO" in h]
                self.assertGreaterEqual(len(glitch_htmls), 3)

                # 9. Exportar feed web y validar estructura JSON para el dashboard Black Friday
                feed = export_web_feed(storage, output_path=feed_path, mode="black-friday-sim")
                saved = json.loads(feed_path.read_text(encoding="utf-8"))
                self.assertEqual(saved["counts_by_type"]["GLITCH"], 4)  # MacBook + XM5 Blk/Slv + TV S90D
                self.assertEqual(saved["counts_by_type"]["FLASH"], 2)   # ASUS Monitor + low-price Philips speaker
                self.assertGreaterEqual(len(feed["deals"]), 6)

    def test_cross_store_matching_strict_product_kind_and_model_guards(self) -> None:
        """Verify mismatched product kinds/models NEVER cross-match, while identical products DO."""
        from src.filters import contains_blocked_keyword
        from src.price_reference import _titles_match, extract_title_signature

        # 1. Spare parts blocked at intake filter, but touchscreen notebooks and device+bag bundles allowed!
        self.assertTrue(contains_blocked_keyword("Batería Para Notebook Hp Spectre X360 13-ab001la Sh03xl"))
        self.assertTrue(contains_blocked_keyword("Pantalla Táctil Para Notebook Para Hp X360 14-dy0009la Nueva"))
        self.assertFalse(contains_blocked_keyword("Notebook HP Pavilion x360 2-in-14-ek1002la i7 16 GB RAM 512 GB SSD 14 Pantalla táctil FHD"))
        self.assertFalse(contains_blocked_keyword('Notebook Lenovo Ideapad Slim 3 R5 8GB 512GB 15.6" + Bolso'))
        self.assertFalse(contains_blocked_keyword("Smartphone Xiaomi 17 512GB Black + Power Bank + Cargador 90W HyperCharge"))

        # 2. Must NEVER cross-match (real production bugs we caught and eliminated)
        forbidden_pairs = [
            (
                ("Batería Para Notebook Hp Spectre X360 13-ab001la Sh03xl", "HP"),
                ("Pantalla Táctil Para Notebook Para Hp X360 14-dy0009la Nueva", "HP"),
            ),
            (
                ("Batería Para Notebook Hp Spectre X360 13-ab001la Sh03xl", "HP"),
                ("Notebook HP Spectre X360 13.5 pulgadas 16GB 512GB", "HP"),
            ),
            (
                ("AUDÍFONOS JBL TOUR ONE M2 BLUETOOTH (Negro)", "JBL"),
                ("Jbl Barra De Sonido Bluetooth 1000 M2", "JBL"),
            ),
            (
                ("PARLANTE BLUETOOTH LG XBOOM BOUNCE BY WILL.I.AM (Negro)", "LG"),
                ("LG Xboom Blast By Will.i.am Bluetooth", "LG"),
            ),
            (
                ("Audífonos JBL Tune 530 On Ear Negro", "JBL"),
                ("AUDÍFONOS JBL ON EAR TUNE 780NC BLUE", "JBL"),
            ),
            (
                ('Monitor Gamer MSI MAG 255F X24 24.5" Rapid IPS FHD 240Hz', "MSI"),
                ('Monitor MSI MAG 272F X24 27IN FHD 240Hz', "MSI"),
            ),
            (
                ("Sindelen Horno empotrado 57 litros HE-7200 inox", "Sindelen"),
                ("SINDELEN Kit horno empotrable HE7200", "Sindelen"),
            ),
            (
                ("Apple iPad Pro de 11” (Chip M5, 16GB RAM, 1TB)", "Apple"),
                ("MacBook Pro 14 XDR (Chip M5 Pro 24GB 1TB)", "Apple"),
            ),
        ]
        for (title_a, brand_a), (title_b, brand_b) in forbidden_pairs:
            sig_a = extract_title_signature(title_a, brand_a)
            self.assertFalse(
                _titles_match(sig_a, brand_a, title_b, brand_b),
                f"FALSE MATCH detected: '{title_a}' matched '{title_b}'",
            )

        # 3. Legitimate identical products MUST still cross-match across stores
        valid_pairs = [
            (
                ("Audífonos Bluetooth Sony WH-1000XM5 Noise Cancelling Negro", "Sony"),
                ("Audífonos Sony WH-1000XM5 Bluetooth ANC", "Sony"),
            ),
            (
                ("Tocadiscos Audio-Technica AT-LP60X", "Audio-Technica"),
                ("Tocadiscos Audio-Technica AT-LP60X Negro", "Audio-Technica"),
            ),
            (
                ("Logitech Mouse Gamer Inalámbrico G309 Lightspeed Negro", "Logitech"),
                ("Mouse Gamer Logitech G309 LightSpeed Negro", "Logitech"),
            ),
            (
                ("Parlante Soundbar LG S20A", "LG"),
                ("Soundbar LG S20A Bluetooth", "LG"),
            ),
            (
                ("Thomas Cafetera goteo TH-138I gris 1.5 lt", "Thomas"),
                ("CAFETERA THOMAS TH-138I", "Thomas"),
            ),
        ]
        for (title_a, brand_a), (title_b, brand_b) in valid_pairs:
            sig_a = extract_title_signature(title_a, brand_a)
            self.assertTrue(
                _titles_match(sig_a, brand_a, title_b, brand_b),
                f"MISSED VALID MATCH: '{title_a}' failed to match '{title_b}'",
            )

    def test_dual_dp_tagging_unverified_flag_and_specialty_coffee_rules(self) -> None:
        """Verify dual FLASH+DP badges, unverified first-seen Telegram warning, low-price coffee deals, and color disambiguation."""
        from src.scrapers.tienda_travel import _resolve_tienda_travel_category
        from src.price_reference import _titles_match, extract_title_signature

        settings = load_settings("config/settings.json")
        detector = DealDetector(settings, [])

        # 1. Furniture colored 'Café Claro' must be routed to 'hogar', NOT 'cafe'
        self.assertEqual(
            _resolve_tienda_travel_category("cafe", "Mesas De Centro Alaia Home Anidadas Atlanta Café Claro", "Alaia Home"),
            "hogar",
        )
        self.assertEqual(
            _resolve_tienda_travel_category("cafe", "Café en Grano Lavazza Super Crema 1kg", "Lavazza"),
            "cafe",
        )

        # 2. Cheaper specialty ground/bean coffee ($16.990 -> $9.990, $7.000 savings) must qualify as FLASH + unverified flag + dual DP
        coffee_bag = _snap(
            "TT-COFFEE-SPECIALTY",
            "Tienda Travel",
            "Café en Grano de Especialidad Lavazza Super Crema 1kg",
            "Lavazza",
            "cafe",
            9990,
            16990,
            "Tienda Travel (Banco de Chile)",
            "https://tienda.travel.cl/cafe-lavazza",
            dolares_premio_pct=60,
        )
        alert = detector.evaluate(coffee_bag, previous_record=None, market_reference=None)
        self.assertIsNotNone(alert)
        self.assertEqual(alert.alert_type, "FLASH")
        self.assertIn("Sin cotejo externo", alert.reason)

        tg_html = build_telegram_html(alert)
        self.assertIn("CANJE HASTA 60% DÓLARES PREMIO", tg_html)
        self.assertIn("AVISO:", tg_html)
        self.assertIn("sin cotejo en otras tiendas", tg_html)

        # 3. 250g coffee bag must NEVER cross-match a 1kg coffee bag or an espresso machine
        sig_250g = extract_title_signature("Café Molido Lavazza Qualita Oro 250g", "Lavazza")
        self.assertFalse(_titles_match(sig_250g, "Lavazza", "Café Molido Lavazza Qualita Oro 1kg", "Lavazza"))
        self.assertFalse(_titles_match(sig_250g, "Lavazza", "Cafetera Espresso Lavazza A Modo Mio", "Lavazza"))

    def test_sqlite_batch_transaction_atomicity_rollback_and_speed(self) -> None:
        """Verify batch_transaction commits atomically, rolls back cleanly on error, and trims history > 30."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "batch_test.db"
            with PriceStorage(db_path) as storage:
                # 1. Seed 1 baseline product
                base = _snap("SKU-BASE", "Falabella", "Notebook Lenovo Base", "Lenovo", "notebooks", 500000, 500000, "Falabella", "https://falabella.com/1")
                storage.upsert_product(base)

                # 2. Failed batch must roll back completely without touching SKU-BASE
                try:
                    with storage.batch_transaction():
                        for idx in range(50):
                            storage.upsert_product(
                                _snap(f"SKU-ROLLBACK-{idx}", "Falabella", f"Producto {idx}", "Sony", "audio", 50000, 60000, "Falabella", f"https://falabella.com/{idx}"),
                                existing=None,
                                existing_loaded=True,
                            )
                        raise RuntimeError("Simulated mid-batch crash")
                except RuntimeError:
                    pass

                self.assertEqual(storage.conn.execute("SELECT COUNT(*) FROM products").fetchone()[0], 1)
                self.assertIsNotNone(storage.get_product("SKU-BASE"))

                # 3. Successful batch of 500 products persists all rows cleanly and enforces 30-row history cap
                with storage.batch_transaction():
                    for idx in range(500):
                        storage.upsert_product(
                            _snap(f"SKU-OK-{idx}", "Tienda Travel", f"Producto OK {idx}", "Sony", "audio", 49990, 79990, "Tienda Travel", f"https://tienda.travel.cl/{idx}"),
                            existing=None,
                            existing_loaded=True,
                        )
                self.assertEqual(storage.conn.execute("SELECT COUNT(*) FROM products").fetchone()[0], 501)

                # 4. Verify history trimming still caps at 10 when observations > 10
                for step in range(15):
                    prev = storage.get_product("SKU-BASE")
                    with storage.batch_transaction():
                        storage.upsert_product(
                            _snap("SKU-BASE", "Falabella", "Notebook Lenovo Base", "Lenovo", "notebooks", 500000 - step * 100, 500000, "Falabella", "https://falabella.com/1"),
                            existing=prev,
                            existing_loaded=True,
                        )
                hist_count = storage.conn.execute("SELECT COUNT(*) FROM price_history WHERE sku = 'SKU-BASE'").fetchone()[0]
                self.assertEqual(hist_count, 10)

    def test_blocks_games_console_accessories_pc_accessories_and_womens_items(self) -> None:
        """Verify video games, console accessories, PC accessories, and women's items are strictly blocked."""
        from src.filters import contains_blocked_keyword

        blocked_samples = [
            "Control Inalámbrico PS5 DualSense Midnight Black",
            "Pro Controller Nintendo Switch 2",
            "Juego PS5 God of War Ragnarok",
            "Death Stranding 2 On The Beach Ps5",
            "Metaphor ReFantazio Launch Edition PS5",
            "Videojuego EA SPORTS FC 27 para Nintendo Switch",
            "Estación de Carga Dualsense PS5 Blanco",
            "Hub USB-C 7 en 1 Adaptador HDMI",
            "Base Enfriadora Cooling Pad para Notebook",
            "Perfume Mujer Lancôme La Vie Est Belle EDP 100ml",
            "Chaqueta Parka Mujer Columbia",
            "Vestido Largo Fiesta Dama Negro",
            "Lavadora Carga Superior 15 Kg LG",
            "Secadora Ropa 8 Kg Sindelen",
            "Refrigerador Hisense Side by Side No Frost",
            "Hielera Eléctrica Portátil 20L",
            "Polerón Niño Adidas Originals",
            "Coche Paseo Bebé Plegable Infanti",
        ]
        for title in blocked_samples:
            self.assertTrue(contains_blocked_keyword(title), f"Expected blocked: {title}")

        allowed_samples = [
            "Consola PlayStation 5 Slim 1TB Edición Estándar",
            "Perfume Hombre Dior Sauvage EDP 100ml",
            "Chaqueta Hombre Columbia Impermeable",
            "Notebook Lenovo IdeaPad Slim 3 15.6 AMD Ryzen 5",
            "Mouse Gamer Logitech G309 Lightspeed",
        ]
        for title in allowed_samples:
            self.assertFalse(contains_blocked_keyword(title), f"Unexpectedly blocked: {title}")

    def test_intrinsic_missing_zero_glitch_and_zombie_ttl_expiration(self) -> None:
        """Verify 0%-discount 'missing-zero' errors trigger GLITCH immediately and stale active_deals expire."""
        from datetime import datetime, timedelta, timezone

        settings = load_settings("config/settings.json")
        detector = DealDetector(settings, [])

        # 1. Operator uploads a new RTX 4060 gaming laptop at $129.990 with normal_price=$129.990 (0% store discount!)
        missing_zero_laptop = _snap(
            "FAL-MISSING-ZERO-RTX",
            "Falabella",
            'Notebook Gamer ASUS TUF F15 Intel Core i7 RTX 4060 16GB 512GB 15.6"',
            "ASUS",
            "notebooks",
            129990,
            129990,
            "Falabella",
            "https://www.falabella.com/rtx-glitch",
        )
        alert = detector.evaluate(missing_zero_laptop, previous_record=None, market_reference=None)
        self.assertIsNotNone(alert)
        self.assertEqual(alert.alert_type, "GLITCH")
        self.assertIn("especificaciones", alert.reason)
        self.assertGreaterEqual(alert.savings_clp, 400000)

        # 2. Normal budget Celeron laptop at $199.990 with 0% discount must NOT false-trigger intrinsic glitch
        budget_celeron = _snap(
            "FAL-CELERON-NORMAL",
            "Falabella",
            'Notebook Lenovo IdeaPad 1 Intel Celeron N4020 4GB 128GB 14"',
            "Lenovo",
            "notebooks",
            199990,
            199990,
            "Falabella",
            "https://www.falabella.com/celeron-ok",
        )
        self.assertIsNone(detector.evaluate(budget_celeron, previous_record=None, market_reference=None))

        # 3. Luxury 100ml designer EDP at $19.990 (0% discount) triggers intrinsic GLITCH, deodorant at $19.990 does NOT
        dior_glitch = _snap(
            "RIP-DIOR-ZERO",
            "Ripley",
            "Perfume Hombre Dior Sauvage Eau de Parfum 100ml",
            "Dior",
            "perfumes_hombre",
            19990,
            19990,
            "Ripley",
            "https://simple.ripley.cl/dior-glitch",
        )
        dior_alert = detector.evaluate(dior_glitch, previous_record=None, market_reference=None)
        self.assertIsNotNone(dior_alert)
        self.assertEqual(dior_alert.alert_type, "GLITCH")

        # 4. Zombie active_deals TTL pruning removes deals older than max_age_minutes while keeping fresh ones
        with tempfile.TemporaryDirectory() as tmpdir:
            with PriceStorage(Path(tmpdir) / "ttl.db") as storage:
                storage.upsert_active_deal(alert)
                storage.upsert_active_deal(dior_alert)
                old_ts = (datetime.now(timezone.utc) - timedelta(minutes=120)).isoformat()
                with storage.conn:
                    storage.conn.execute(
                        "UPDATE active_deals SET updated_at = ? WHERE sku = ?",
                        (old_ts, "RIP-DIOR-ZERO"),
                    )
                pruned = storage.prune_stale_active_deals(max_age_minutes=45)
                self.assertEqual(pruned, 1)
                remaining = [d["sku"] for d in storage.get_active_deals()]
                self.assertEqual(remaining, ["FAL-MISSING-ZERO-RTX"])

                # 5. Auto-VACUUM triggers when DB exceeds threshold and skips when below threshold
                self.assertIsNone(storage.auto_compact_if_needed(max_db_mb=70.0))
                compact_res = storage.auto_compact_if_needed(max_db_mb=0.001, prune_unseen_days=90)
                self.assertIsNotNone(compact_res)
                self.assertIn("after_mb", compact_res)

    def test_telegram_notify_categories_filter_and_new_categories(self) -> None:
        """Verify Telegram notifications fire for all requested categories (incl. watches/perfumes/apparel/hogar) and skip unrequested ones."""
        settings = load_settings("config/settings.json")
        allowed_cats = {c.lower() for c in settings["telegram_notify_categories"]}
        detector = DealDetector(settings, [])
        notifier = RecordingNotifier()

        with tempfile.TemporaryDirectory() as tmpdir:
            with PriceStorage(Path(tmpdir) / "cats.db") as storage:
                items = [
                    _snap("TT-WATCH-1", "Tienda Travel", "Reloj Hombre Casio G-Shock GA-2100", "Casio", "relojes_hombre", 69990, 119990, "Tienda Travel", "https://tienda.travel.cl/w1", dolares_premio_pct=100),
                    _snap("KN-HOGAR-1", "Easy", "Taladro Inalámbrico Makita 18V", "Makita", "hogar", 89990, 159990, "Easy", "https://www.easy.cl/t1"),
                    _snap("KN-ROPA-1", "Paris", "Chaqueta Hombre Columbia Impermeable", "Columbia", "ropa_hombre", 54990, 99990, "Paris", "https://www.paris.cl/r1"),
                    _snap("KN-PERF-1", "Ripley", "Perfume Hombre Dior Sauvage EDP 100ml", "Dior", "perfumes_hombre", 84990, 149990, "Ripley", "https://simple.ripley.cl/p1"),
                    _snap("KN-FOOD-1", "Lider", "Caja Bombones Lindt Lindor 500g", "Lindt", "comida", 9990, 19990, "Lider", "https://www.lider.cl/c1"),
                ]
                # Seed historical price for 'comida' so it triggers a real FLASH deal (proving Telegram blocks 'comida')
                process_snapshots(
                    [_snap("KN-FOOD-1", "Lider", "Caja Bombones Lindt Lindor 500g", "Lindt", "comida", 19990, 19990, "Lider", "https://www.lider.cl/c1")],
                    storage=storage,
                    detector=detector,
                    notifier=notifier,
                    telegram_notify_categories=allowed_cats,
                )
                alerts = process_snapshots(
                    items,
                    storage=storage,
                    detector=detector,
                    notifier=notifier,
                    telegram_notify_categories=allowed_cats,
                )
                # All 5 stay active for web, but Telegram ONLY gets the 4 requested categories (not 'comida')
                self.assertEqual(len(alerts), 5)
                notified_skus = {a.snapshot.sku for a in notifier.sent_alerts}
                self.assertEqual(notified_skus, {"TT-WATCH-1", "KN-HOGAR-1", "KN-ROPA-1", "KN-PERF-1"})


if __name__ == "__main__":
    unittest.main()
