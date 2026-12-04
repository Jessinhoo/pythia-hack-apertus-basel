# Frag d'CSS after login

Status: concept, not built. Requested by CSS in the partner workshop on 2026-12-04 (task J2).

## Starting point

The prototype serves customers who are not logged in. It knows no contract data, so it asks for the deductible (Franchise) and the invoice amount, or for an upload of the statement of benefits. After a login to myCSS the assistant could read these values itself. The customer no longer types numbers, and misheard numbers disappear.

## Flow

1. **Login as today.** The customer logs in to the myCSS app. Login, session and two-factor check stay with CSS. The assistant never sees a password.
2. **Consent per conversation.** With the first question the assistant asks: "May I look at your deductible, your current year totals and your latest statements for this question?" Without a yes it works as it does today, without login.
3. **Short-lived token.** After the yes, myCSS issues a token that is read-only, limited to this customer, to a few data fields and to the length of the conversation (proposal: 15 minutes).
4. **Read instead of ask.** Through a narrow internal interface the assistant fetches exactly these fields:
   - chosen deductible and insurance model
   - year totals: deductible and co-payment (Selbstbehalt) already paid
   - lines of the latest statements of benefits (date, service, amount, customer share, CSS share)
5. **Calculate and explain as today.** The calculator (`src/tools/calculator.py`, `cost_share`) and the sources stay the same. Only the numbers now come from the contract instead of the input. The confirmation question is dropped for numbers from the contract and kept for numbers the customer says herself.
6. **Handover with context.** If a person is needed, the assistant passes a summary to customer service. Because the customer is logged in, CSS can match the request to her file. The summary itself contains no personal data.
7. **End of conversation.** The token expires. The assistant stores neither the conversation nor contract data.

## What the assistant must never do

- write: no change of deductible, no submission of invoices, no change of address
- interpret health data: diagnoses or types of service are not assessed medically
- read data of other people, including family members on the same policy, unless they consent themselves
- pass data to services outside the CSS infrastructure

## Operation

- Apertus 70B and speech recognition (Flix, Whisper as fallback) run in Switzerland (CSCS or the CSS data centre). No data goes to US providers. Note: the prototype's public jury link currently runs through a Cloudflare tunnel; a production setup would not.
- The interface to the assistant sits behind the existing security gateway of the myCSS app.
- Every access is logged: who, when, which fields. Conversation content is not logged.
- The widget stays a web component that can be embedded in the existing app (Ionic/Angular). The app passes the token as an attribute.

## Legal frame (to be checked)

Health-related data are sensitive personal data under the revised Swiss Data Protection Act (DSG). Before any use, a data protection impact assessment is needed, plus a review by CSS data protection and, because of the KVG data, by compliance. This concept only shows the technical direction and does not replace a legal review.

## Benefit compared with the prototype

- fewer questions per conversation, because deductible and year totals are known
- no errors from misheard numbers (Whisper once turned "300 Franken" into "3,5 Franken")
- a precise answer about the specific statement instead of a general example
