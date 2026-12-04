# Official sources for the knowledge base

Rebuilds the documents in `src/data/docs/` that quote Fedlex (KVG/KVV), the BAG, ch.ch and css.ch
in German, French and Italian. Every heading in the output is followed by a source line (URL,
legal version, retrieval date), so each chunk of the index keeps its source.

Run from this folder (network access to www.fedlex.admin.ch, fedlex.data.admin.ch, www.bag.admin.ch,
www.ch.ch and www.css.ch needed):

```bash
mkdir -p kb_raw kb_out
B=https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/1995
for l in de fr it; do
  curl -sS -o kb_raw/kvg_$l.html "$B/1328_1328_1328/20260701/$l/html/fedlex-data-admin-ch-eli-cc-1995-1328_1328_1328-20260701-$l-html-2.html"
  curl -sS -o kb_raw/kvv_$l.html "$B/3867_3867_3867/20260801/$l/html/fedlex-data-admin-ch-eli-cc-1995-3867_3867_3867-20260801-$l-html-2.html"
done
for s in krankenversicherung-kostenbeteiligung-fuer-in-der-schweiz-wohnhafte-versicherte krankenversicherung-praemien-und-kostenbeteiligung krankenversicherung-das-wichtigste-in-kuerze krankenversicherung-versicherungsmodelle-mit-eingeschraenkter-wahl-der-leistungserbringer priminfo-der-offizielle-praemienrechner-des-bundes; do
  python3 bag.py https://www.bag.admin.ch/de/$s > kb_raw/bag_$s.json
done
i=0; for p in richtig-versichert/gut-zu-wissen/kostenbeteiligung schnell-erledigt/selber-erledigen/versicherung-anpassen/franchise-aendern meine-gesundheit/beratung/medizinischer-rat-24h schnell-erledigt/kontakt richtig-versichert/gut-zu-wissen/rechnung-zahlung richtig-versichert/gut-zu-wissen/krankenkasse-wechseln; do
  i=$((i+1)); python3 css.py https://www.css.ch/de/privatkunden/$p.html > kb_raw/css_$i.json
done
python3 chch.py kb_raw
python3 build.py kb_raw kb_out   # then copy kb_out/*.md to src/data/docs/
```

The legal versions (KVG 1.7.2026, KVV 1.8.2026) are the ones in force on the retrieval date; for a
newer version, look up the file URLs on fedlex.data.admin.ch (SPARQL endpoint) and change the dates
in `build.py` (`LAW`) and the curl lines above.
