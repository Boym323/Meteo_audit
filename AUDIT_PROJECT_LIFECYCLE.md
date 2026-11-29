# Životní cyklus auditních projektů

> **Závazná zásada vlastníka (2026-11-23):** MariaDB/PBS zálohy, jejich
> kontrola a restore testy jsou mimo rozsah. Nevytvářet zálohy ani nové DB/LXC
> instance a neblokovat jimi projekt. Stav obnovitelnosti je vlastníkem
> přijaté riziko. Jednotlivé změny přesto vyžadují transakční audit,
> konkrétní schválení a rollback samotné změny. Archivace unikátních
> auditních zdrojů není zálohováním DB. Viz
> `docs/issue26-owner-decision-ignore-backups.md`.

1. Proveď audit podle schválené metodiky a zachovej původní evidenci.
2. Validuj rozsah, počty, časovou zónu, jednotky, QC stavy, přirozené klíče
   a kontrolní součty.
3. Strukturované výstupy ukládej do schváleného auditního schématu. Import
   musí mít manifest s SHA-256 a původem, unikátní klíče pro idempotenci,
   transakční staging, ověřené počty a rollback. Stavy `RESTORED`,
   `ESTIMATED`, `UNAPPROVED`, `PROTECTED` a další uchovej beze změny. Uložení
   není schválení ani publikace.
4. Kód, SQL, testy, dokumentaci a anonymizované souhrny ukládej do
   odpovídajícího existujícího GitHub repozitáře. Před commitem kontroluj
   tajemství a `.gitignore`; raw DB data, přístupy, privátní logy a neveřejné
   objemné exporty do veřejného Gitu nepatří.
5. Unikátní objemné auditní zdroje archivuj na schválené trvalé úložiště,
   pokud se mají odstranit jejich lokální kopie. Eviduj cestu, velikost,
   SHA-256, účel, datum a vazbu na Git commit/auditní import. SQLite čti
   konzistentně s případnými WAL soubory a ZIP ověř integritou. Nevytvářej ani
   nekontroluj DB dumpy nebo zálohy.
6. Před odstraněním auditní kopie ověř hash a čitelnost její archivní kopie,
   provozní závislosti a postup obnovení samotného artefaktu. To není DB restore
   test. Automatická retence nesmí mazat nearchivované auditní výsledky.

## Retence a prostor

- ZFS snapshoty a Proxmox/PBS či MariaDB zálohy jsou mimo rozsah; auditní
  projekt je nekontroluje ani nemaže. Auditní databáze a nearchivované podklady
  se nesmí mazat automaticky.
- Journal má limit 150 MB a retenci 30 dní; před retencí zachovej potřebné
  předprodukční důkazy v projektových reportech.
- Historické web releasy se mažou pouze podle schválené retenční politiky po
  ověření aktuálního symlinku, backendové kompatibility a rollbacku.
- Kamerovou retenci měň až po dohodě požadovaného časového pokrytí; nemaž právě
  zapisované ani indexované soubory.
- Pravidelná kontrola prostoru je reportovací (`df`, `du`, růst, mounty,
  journal, otevřené unlinkované soubory a stav release). DB/PBS zálohy
  nekontroluje. Mazání vyžaduje samostatné výslovné schválení.

## Schválení databázové změny

Před každým DDL, grantem nebo importem předlož přesný SQL diff, cílové
objekty, zdrojový/DDL SHA-256, přirozené klíče, počty, QC stavy, oprávnění,
transakční/append-only chování, validační SELECT a rollback. Čekej na výslovné
schválení této konkrétní změny. Testy na syntetické izolované MariaDB v CI jsou
povolené a nenahrazují schválení živé změny. Nikdy nepřepisuj produkční
`archive`, WeeWX ani původní měření.
