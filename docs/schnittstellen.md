# Interfaces

Template for the four interfaces from the "Tech-Bauplan" tab. **Content is decided by Tim.**
Change an interface only via issue + PR, and note the decision in `docs/adr/`.

---

## 1. Request

How a request enters the system (frontend -> core).

- **Owner:** _TBD_
- **Format:**

```json
{
  "TODO": "fields"
}
```

- **Required fields:** _TBD_
- **Example:** _TBD_

---

## 2. Standard output

What the pipeline returns for every request (core -> frontend / eval).

- **Owner:** _TBD_
- **Format:**

```json
{
  "TODO": "fields"
}
```

- **Required fields:** _TBD_
- **Error case:** _TBD_
- **Example:** _TBD_

---

## 3. Knowledge query

How core queries `knowledge/` (RAG).

- **Owner:** _TBD_
- **Input:** _TBD_
- **Output (incl. sources):** _TBD_
- **Example:** _TBD_

---

## 4. Tool calls

How the model calls tools in `tools/` (via `core/model.py`, `tools=` argument).

- **Owner:** _TBD_
- **Tool definition format:** _TBD_
- **Call / result format:** _TBD_
- **Error handling:** _TBD_
- **Example:** _TBD_
