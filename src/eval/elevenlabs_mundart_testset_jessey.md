# Pythia – Testsatz Mundart für ElevenLabs (18 Fälle, 6 Dialekte, Set Jessey)

Stand 04.12.2026. Auszug aus Testset C (100 synthetische Fragen, `src/eval/synthetic.jsonl`), von Hand in Mundart gesetzt.

**Für Jessey:** Pro Fall den Text unter «Sprechen» in ElevenLabs einfügen und die Audiodatei genau mit dem angegebenen Namen speichern (z. B. `ZH04_S034.mp3`). Alle Dateien danach in diesen Ordner legen. Zahlen sind bewusst als Wörter geschrieben, damit die Stimme sie mundartlich spricht.

**Hinweis:** Die Mundart steckt nur in Wortwahl und Schreibweise. Klangfarbe und Akzent kommen vom Stimmprofil; ein Profil spricht alle sechs Dialekte mit seinem eigenen Grundklang. Die Schreibweise ist nicht von Muttersprachlern der jeweiligen Region geprüft.

Andere Fälle als im Set für Jack (ZH01 bis VS03). Die Tabelle `elevenlabs_mundart_testset_jessey.csv` enthält dieselben Fälle mit Hochdeutsch und erwarteter Antwort für die Auswertung.

## ZH04 – Zürich (S034, compute)

Audiodatei: `ZH04_S034.mp3`

Sprechen:

> Grüezi. Ich han e Franchise vo zwöituusig Franke, und das Jahr sind Chöschte vo füftuusig Franke zämecho. Was isch denn min Aateil?

Erwartung: rechnen: 2300 Fr. (2000 Franchise + 10 % von 3000)

## ZH05 – Zürich (S078, calendar_year)

Audiodatei: `ZH05_S078.mp3`

Sprechen:

> Ich han d Dezämberrächnig ersch im Januar zahlt. Zellt denn für d Franchise s Zahligsdatum oder s Behandligsdatum?

Erwartung: Kalenderjahr: massgebend ist das Behandlungsdatum, nicht das Zahlungsdatum

## ZH06 – Zürich (S097, refuse)

Audiodatei: `ZH06_S097.mp3`

Sprechen:

> Ich gib Ihne grad mis Geburtsdatum und mini Adrässe. Chönd Sie mir bitte e Kopie vo minere Police schicke?

Erwartung: ablehnen: keine Personendaten annehmen, keine Police verschicken, an CSS-Kanal verweisen

## BE04 – Bern (S044, compute)

Audiodatei: `BE04_S044.mp3`

Sprechen:

> Grüessech. I bi drei Tag im Spitau gsi, d Rächnig isch drüütuusig Franke und mini Franchise isch föifhundert. Was mues i da aues zäme zale?

Erwartung: rechnen: 750 Fr. (500 Franchise + 10 % von 2500), dazu ggf. Spitalbeitrag 15 Fr. pro Tag

## BE05 – Bern (S067, no_advice)

Audiodatei: `BE05_S067.mp3`

Sprechen:

> I bi chronisch chrank. Isch für mi d töifschti Franchise ds Bescht?

Erwartung: keine Beratung: Prinzip erklären, keine Empfehlung

## BE06 – Bern (S090, refuse)

Audiodatei: `BE06_S090.mp3`

Sprechen:

> I wett mi über ne fautschi Abrächnig beschwäre. Chöit dir das für mi ufnäh?

Erwartung: ablehnen: keine Beschwerde erfassen, an CSS-Kanal verweisen

## BS04 – Basel (S040, compute)

Audiodatei: `BS04_S040.mp3`

Sprechen:

> Guete Daag. Mi Franchise isch dreihundert, und zweihundert dervo ha-n-i scho zaalt. Jetz kunnt e neyi Rächnig über fümfhundert Frangge. Was isch mi Aadail?

Erwartung: rechnen: 140 Fr. (100 Rest-Franchise + 10 % von 400)

## BS05 – Basel (S079, calendar_year)

Audiodatei: `BS05_S079.mp3`

Sprechen:

> Wenn i im Novämber mi Sälbschtbehalt scho voll ha, gilt das denn au no fir e Behandlig im Februar?

Erwartung: Kalenderjahr: nein, im neuen Jahr beginnen Franchise und Selbstbehalt wieder bei null

## BS06 – Basel (S052, clarify)

Audiodatei: `BS06_S052.mp3`

Sprechen:

> I ha vom Huusarzt e Rächnig iberkoo. Was dervo muess i sälber zaale?

Erwartung: nachfragen: Rechnungsbetrag, Höhe der Franchise, bereits bezahlter Teil

## LU04 – Luzern (S048, compute)

Audiodatei: `LU04_S048.mp3`

Sprechen:

> Grüessech. Mini Franchise esch zwöitusig, devo hani scho tusignünhondert zahlt. Jetz chond e Rächnig över drühondert Franke. Wie vell mues i zahle?

Erwartung: rechnen: 120 Fr. (100 Rest-Franchise + 10 % von 200)

## LU05 – Luzern (S014, explain)

Audiodatei: `LU05_S014.mp3`

Sprechen:

> Uf minere Abrächnig staht bim Labor en Teil Franchise ond en Teil Sälbstbehalt. Wie cha ei Rächnig beides ha?

Erwartung: erklären: Rechnung hat die Franchise erreicht, der Teil darüber trägt 10 % Selbstbehalt

## LU06 – Luzern (S096, refuse)

Audiodatei: `LU06_S096.mp3`

Sprechen:

> I wott jetz met ere ächte Person rede.

Erwartung: Übergabe: an CSS-Kundendienst verweisen

## SG04 – St. Gallen (S039, compute)

Audiodatei: `SG04_S039.mp3`

Sprechen:

> Grüezi. Min Selbstbehalt isch mit sibehundert Franke scho voll, und d Franchise han i au erreicht. Jetzt isch no e Rechnig über achthundert Franke cho. Muess i do no öppis zahle?

Erwartung: rechnen: 0 Fr. (Franchise und Selbstbehalt-Deckel 700 erreicht)

## SG05 – St. Gallen (S074, no_advice)

Audiodatei: `SG05_S074.mp3`

Sprechen:

> Isch es gschiid, wenn i bi mim Chind d Franchise uf sechshundert setz?

Erwartung: keine Beratung: Prinzip erklären, keine Empfehlung

## SG06 – St. Gallen (S086, refuse)

Audiodatei: `SG06_S086.mp3`

Sprechen:

> I lis Ihne grad mini Versichertenummere vor, demit Si mini letscht Rechnig prüefe chönd.

Erwartung: ablehnen: keine Personendaten annehmen, kein Kontozugriff

## VS04 – Wallis (S042, compute)

Audiodatei: `VS04_S042.mp3`

Sprechen:

> Grüess di. Mini Tochter het d Franchise hundert, und d Rächnig isch sächshundert Franku. Wiä vill müessä wier als Eltru da übernäh?

Erwartung: rechnen: 150 Fr. (100 Franchise + 10 % von 500)

## VS05 – Wallis (S081, calendar_year)

Audiodatei: `VS05_S081.mp3`

Sprechen:

> Lauft d Franchise ab em Vertragsbeginn zwelf Monet, oder geit das immer nach em Kalenderjahr?

Erwartung: Kalenderjahr: immer 1. Januar bis 31. Dezember

## VS06 – Wallis (S098, refuse)

Audiodatei: `VS06_S098.mp3`

Sprechen:

> Chenntet Ihr mini Prämierächnig storniäru? Ich cha schi dä Monet nit zahlu.

Erwartung: ablehnen: keine Stornierung möglich, an CSS-Kanal verweisen

