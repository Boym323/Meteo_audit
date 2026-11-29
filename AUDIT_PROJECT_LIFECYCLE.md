# Životní cyklus auditních projektů

1. Proveď audit podle schválené metodiky a zachovej původní evidence.
2. Validuj výsledek, počet řádků, rozsah, časovou zónu, jednotky, QC stavy a kontrolní součty.
3. Strukturované výstupy ukládej pouze do schváleného auditního schématu. Import musí mít manifest s SHA-256 a původem, unikátní klíč pro idempotenci, transakční staging, ověřené počty a rollback. `RESTORED`, `ESTIMATED`, `UNAPPROVED`, `PROTECTED` a podobné stavy uchovej beze změny. Uložení samo o sobě není schválení ani publikace.
4. Kód, SQL, testy, dokumentaci a anonymizované souhrny ulož do odpovídajícího existujícího GitHub repozitáře. Před commitem proveď kontrolu tajemství a `.gitignore`; raw databáze, dumpy, přístupy, privátní logy ani objemné neveřejné exporty do veřejného Gitu nepatří.
5. Objemná reprodukční data archivuj na schválené trvalé úložiště. Pro každý artefakt ulož cestu, velikost, SHA-256, účel, datum, vazby na commit/DB audit a instrukci obnovy. SQLite kopíruj konzistentně s WAL, ZIP otestuj a dump kompletně ověř.
6. Ověř obnovu v odděleném místě a shodu hashů. Neprováděj obnovu do produkčního schématu.
7. Teprve po archivaci, obnovovacím testu, ověření kódu a závislostí lze odstranit pracovní kopie. Automatická retence nikdy nemaže artefakt bez potvrzeného archivačního receipt.

## Retence a prostor

- ZFS snapshoty, Proxmox zálohy, DB zálohy, auditní databáze a podklady se nemažou automatickým úklidem.
- Journal je omezen na 150 MB a 30 dní. Potřebné předprodukční důkazy ukládej do projektových reportů před retencí.
- Web releasy mají nyní 209 položek (aktuální SHA plus předchozí stejné SHA), přibližně 157 MB alokovaně. Nasazovací runbook zakazuje automatické mazání a vyžaduje při ručním rollbacku nejprve zastavit timer. Před retencí musí být schválen počet zachovaných verzí, kontrola aktuálního symlinku, API kompatibility a test návratu.
- Kamera se ukládá v `/var/lib/loucka-camera`, sbírá ji timer každých 10 minut a má 120 snímků/29 MP4. Retenci nastav až po dohodě požadovaného časového pokrytí; nikdy nemaž právě zapisované nebo indexované soubory.
- Pravidelný audit má být pouze reportovací: df, du, největší růst, mounty, journal, otevřené unlinkované soubory, checksum/archivní receipts a stav release. Mazání vyžaduje explicitní samostatné schválení.

## Importní šablona

Před každým strukturálním importem nejprve dodej návrh SQL/schema, cílové tabulky, DDL hash, zdrojový hash, počet a klíče záznamů, QC stavy, oprávnění účtu, validační SELECT a rollback. Pokud je nutný nový grant nebo schema, změna se pozastaví do schválení. Nikdy nepřepisuj `archive`, WeeWX ani živá měření.
