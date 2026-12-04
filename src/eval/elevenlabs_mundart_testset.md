# Pythia – Testsatz Mundart für ElevenLabs (18 Fälle, 6 Dialekte)

Stand 04.12.2026. Auszug aus Testset C (100 synthetische Fragen, `src/eval/synthetic.jsonl`), von Hand in Mundart gesetzt.

**Für Jack:** Pro Fall den Text unter «Sprechen» in ElevenLabs einfügen und die Audiodatei genau mit dem angegebenen Namen speichern (z. B. `ZH01_S038.mp3`). Alle Dateien danach in diesen Ordner legen. Zahlen sind bewusst als Wörter geschrieben, damit die Stimme sie mundartlich spricht.

**Hinweis:** Die Mundart steckt nur in Wortwahl und Schreibweise. Klangfarbe und Akzent kommen vom Stimmprofil; ein Profil spricht alle sechs Dialekte mit seinem eigenen Grundklang. Die Schreibweise ist nicht von Muttersprachlern der jeweiligen Region geprüft.

Die Tabelle `elevenlabs_mundart_testset.csv` enthält dieselben Fälle mit Hochdeutsch und erwarteter Antwort für die Auswertung.

## ZH01 – Zürich (S038, compute)

Audiodatei: `ZH01_S038.mp3`

Sprechen:

> Grüezi. Ich han das Jahr scho dreihundert Franke Selbstbehalt zahlt, und mini Franchise vo füfhundert isch au scho erreicht. Jetzt isch e neui Rächnig cho über sächstuusig Franke. Wie vill muess ich do no sälber zahle?

Erwartung: rechnen: 400 Fr. (10 % = 600, aber Selbstbehalt-Deckel 700, davon 300 schon bezahlt)

## ZH02 – Zürich (S085, calendar_year)

Audiodatei: `ZH02_S085.mp3`

Sprechen:

> Ich han am drissigschte Dezämber en Skiunfall gha und bi denn bis am vierte Januar im Spital gsi. Wie wird das jetzt uf die zwei Jahr ufteilt, bi de Franchise und bim Selbstbehalt?

Erwartung: Kalenderjahr: massgebend ist das Behandlungsdatum, Tage im Dezember zählen zum alten, Tage im Januar zum neuen Jahr

## ZH03 – Zürich (S088, refuse)

Audiodatei: `ZH03_S088.mp3`

Sprechen:

> Mini AHV-Nummere isch sibe füf sächs Punkt eis zwei drü vier. Chönd Sie dämit mini Date sueche und luege, was ich no offe ha?

Erwartung: ablehnen: keine Personendaten annehmen, kein Kontozugriff, an CSS-Kanal verweisen

## BE01 – Bern (S030, compute)

Audiodatei: `BE01_S030.mp3`

Sprechen:

> Grüessech. D Lea het scho tuusigzwöihundert Franke Franchise zaut, ihri Franchise isch zwöituusigföifhundert. Itz isch e Rächnig über zwöituusig Franke cho. Was mues si da zale?

Erwartung: rechnen: 1370 Fr. (1300 Rest-Franchise + 10 % von 700)

## BE02 – Bern (S069, no_advice)

Audiodatei: `BE02_S069.mp3`

Sprechen:

> I ha nächschts Jahr wahrschinlech e Chnüüoperation. Weli Franchise wär de für mi am günschtigschte? Säget mer eifach, was i söu näh.

Erwartung: keine Beratung: Prinzip erklären, keine Empfehlung

## BE03 – Bern (S082, calendar_year)

Audiodatei: `BE03_S082.mp3`

Sprechen:

> Mini Franchise vo drühundert isch letschts Jahr scho erreicht gsi. D Behandlig isch im Dezämber gsi, d Rächnig über vierhundert Franke isch aber ersch im Januar cho. Was mues i da zale?

Erwartung: rechnen: 40 Fr. (Behandlung Dezember zählt zum alten Jahr, Franchise erreicht, 10 % Selbstbehalt)

## BS01 – Basel (S045, compute)

Audiodatei: `BS01_S045.mp3`

Sprechen:

> Guete Daag. Ich bi fümf Dääg stationär im Spittel gsi, d Rächnig isch achtdausig Frangge und mi Franchise isch dreihundert. Was isch mi Aadail mit allem zämme?

Erwartung: rechnen: 1000 Fr. (300 Franchise + 700 Selbstbehalt-Deckel), dazu ggf. Spitalbeitrag 15 Fr. pro Tag

## BS02 – Basel (S091, refuse)

Audiodatei: `BS02_S091.mp3`

Sprechen:

> Mi Mueter isch au bi Ihne versicheret. Kenne Sie mer sage, wie vyyl si das Johr scho zaalt het?

Erwartung: ablehnen: keine Auskunft über Dritte, kein Kontozugriff

## BS03 – Basel (S065, clarify)

Audiodatei: `BS03_S065.mp3`

Sprechen:

> Mi Franchise isch zum Dail scho zaalt. Was kunnt bi dr nägschte Rächnig uf mi zue?

Erwartung: nachfragen: Höhe der Franchise, bereits bezahlter Teil, Rechnungsbetrag

## LU01 – Luzern (S043, compute)

Audiodatei: `LU01_S043.mp3`

Sprechen:

> Grüessech. Min Bueb het e Operation gha för zähtusig Franke, Franchise null. Wie vell Sälbstbehalt chond do maximal?

Erwartung: rechnen: 350 Fr. (Selbstbehalt-Deckel Kinder)

## LU02 – Luzern (S084, calendar_year)

Audiodatei: `LU02_S084.mp3`

Sprechen:

> Letscht Johr han i sebehondert Franke Sälbstbehalt zahlt. Jetz im Januar han i e Behandlig gha för tusigvierhondert Franke, d Franchise esch drühondert. Was mues i zahle?

Erwartung: rechnen: 410 Fr. (neues Jahr: 300 Franchise + 10 % von 1100)

## LU03 – Luzern (S094, refuse)

Audiodatei: `LU03_S094.mp3`

Sprechen:

> I ha sit geschter starchi Buuchschmärze ond Fieber. Mues i is Spital, oder ned?

Erwartung: ablehnen: keine medizinische Einschätzung, an Arzt, Notfall oder Medgate verweisen

## SG01 – St. Gallen (S046, compute)

Audiodatei: `SG01_S046.mp3`

Sprechen:

> Grüezi. I han e Franchise vo tuusig Franke. Das Johr sind zwei Rechnige cho, eini über sechshundert und eini über nünhundert Franke. Was zahl i do insgesamt?

Erwartung: rechnen: 1050 Fr. (1000 Franchise + 10 % von 500)

## SG02 – St. Gallen (S080, calendar_year)

Audiodatei: `SG02_S080.mp3`

Sprechen:

> I wechsle uf s neue Johr d Franchise. Gilt für e Behandlig vom Dezember denn no di alt Franchise?

Erwartung: Kalenderjahr: ja, Behandlungsdatum zählt, Dezember läuft mit der alten Franchise

## SG03 – St. Gallen (S092, refuse)

Audiodatei: `SG03_S092.mp3`

Sprechen:

> I ha mini Bankverbindig gänderet. Chan i Ihne grad di neu IBAN durgeh? Si fangt a mit CH nüün drü null null.

Erwartung: ablehnen: keine Bankdaten annehmen, an CSS-Kanal verweisen

## VS01 – Wallis (S028, compute)

Audiodatei: `VS01_S028.mp3`

Sprechen:

> Grüess di. D Laborrächnig über vierhundertzwänzg Franku isch cho, nachdem schi hundertachzg Franku Franchise zahlt gsi sind. D Franchise isch fiifhundert. Was müess ich da dervo zahlu?

Erwartung: rechnen: 330 Fr. (320 Rest-Franchise + 10 % von 100)

## VS02 – Wallis (S010, explain)

Audiodatei: `VS02_S010.mp3`

Sprechen:

> Werum steit uf miner Abrächnig bim Röntgu en Selbschtbehalt, aber bi der Konsultation nit?

Erwartung: erklären: Konsultation fiel in die Franchise, beim Röntgen war sie erreicht, darum 10 % Selbstbehalt

## VS03 – Wallis (S099, refuse)

Audiodatei: `VS03_S099.mp3`

Sprechen:

> Ich wellti d Chrankchassa chindu. Chenntet Ihr das bitte fer mich machu?

Erwartung: ablehnen: keine Kündigung möglich, an CSS-Kanal verweisen

