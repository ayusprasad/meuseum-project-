# Gunakali Ragini · live RAG review

On 16 December 2026 the PDF’s QR code resolved to **Gunakali Ragini**, accession **1954.261**. I sent the 40 questions below as independent English text requests to [the LAN app](http://10.240.13.95:8000/artifact/CMA-131671) using `POST /api/chat` and artifact ID `CMA-131671`. I compared the returned text and citations with the [original PDF](../../MuseumGuide_Docker_Bundle/knowledge/gunakali-ragini/CMA-131671_Gunakali_Ragini.pdf).

| Outcome | Count | What it means |
|---|---:|---|
| Answered | 29 | The cited page supports the requested detail. |
| Partial | 3 | The app gives the available evidence and states the limit. |
| Unavailable | 8 | The record omits the requested fact. The app declines to guess and provides no citation. |

The PDF identifies Ragamala as a series without giving a general definition (19). It says the paintings were made for sale without naming a group of buyers (21). It calls the raga a wintertime raga without explaining the association (23). In question 14 the woman holds an instrument. The text never identifies the instrument by name, so question 37 should receive a different response.

## What changed

- The indexer now passes graph edges to storage in the expected format and reports failed ingestion in readiness. The parser preserves individual catalogue fields, dimensions, ownership transfers and exhibitions.
- The chat route checks each source against the scanned record and active index version. It can return a verified field or select a passage from a ranked section. It checks that the requested detail is present before returning an excerpt.
- The validator checks the relevant source even when other entries share the page. The scorer can read indexed metadata. Standard notices about missing information are kept separate from quoted source text.

## How the app processed these requests

```mermaid
flowchart TD
    A[PDF in knowledge folder] --> B[Parse catalogue fields and section entries]
    B --> C[Embed passages and publish a version in local pgvector]
    C --> D[Bind the scanned artwork and verify its current index]
    Q[Visitor question] --> D
    D --> E{What evidence is needed?}
    E -->|Catalogue fields| F[Read the verified field values]
    E -->|Detail absent| N[Say what is unavailable]
    E -->|Passages| G[Search vectors, full text and graph within the artwork]
    G --> H[Rerank and check topic, dates and other constraints]
    H -->|Direct match| I[Select a verbatim excerpt]
    H -->|Synthesis needed| J[Generate from verified context with local Ollama]
    H -->|No support| N
    F --> K[Check each claim and its source page]
    I --> K
    J --> K
    K -->|Supported| L[Return cited text and note any gaps]
    K -->|No supported claims| N
```

Nine requests used catalogue fields, 23 used scoped retrieval and cited excerpts, and eight stopped when the requested detail was absent. None required text generation or web access. All 40 streamed responses matched the final API text. The API calls missing evidence `Incorrect` in its retrieval grade. For questions 33–40 the expected visitor response is an explicit refusal. The table labels those responses **Unavailable**.

The checks covered the live text endpoint. They do not establish the accuracy of unrestricted generation or every possible rewording.

I also ran 24 additional questions about this artwork and seven checks across three other records. These included asking for the image size alone, asking for both size fields, combining a known date with an unknown maker, and retrieving details about flowers without naming a section. For example, “Which flowers does the heroine pluck?” returned the page 1 verse identifying mandara flowers. The other records were CMA-102578, WAM-25935 and CMA-103669.

## Local index check

The 200 folders contained 200 PDFs. All paths and SHA-256 hashes matched active records in local PostgreSQL. Each of the 4,038 active pgvector rows had a nonzero 384-dimensional vector. The stored text, filename, page, section, document ID, embedding position and version matched the published passages for every record. Gunakali Ragini contributed 22 rows. This measures indexing coverage across the collection. Answer quality was checked separately.

PDF SHA-256 `f8b36ffcaf117460f66d211e5dd83c8bc1e765de7b1aceadcbb47efb5a42dc35`

## Responses

The table reproduces the API answers with repeated filename markers moved into the page column. The source is the same PDF throughout.

### Catalogue details

| # | Visitor question | Outcome | Response | PDF page |
|---:|---|---|---|---|
| 1 | What is Gunakali Ragini? | Answered | Title: Gunakali Ragini<br>Date: c. 1750<br>Culture or place: Northwestern India, Rajasthan, Jaipur<br>Object type: Painting | 1 |
| 2 | What is the accession number of this artwork? | Answered | Accession number: 1954.261 | 1 |
| 3 | When was this painting created? | Answered | Date: c. 1750 | 1 |
| 4 | Where was this artwork created? | Answered | Culture or place: Northwestern India, Rajasthan, Jaipur | 1 |
| 5 | Which museum currently houses Gunakali Ragini? | Answered | The Cleveland Museum of Art, Cleveland, OH | 1 |
| 6 | What materials and techniques were used to create this painting? | Answered | Materials and technique: Gum tempera and gold on paper | 1 |
| 7 | What are the dimensions of the painting? | Answered | Dimensions (Image): 23.6 x 15.6 cm (9 5/16 x 6 1/8 in.)<br>Dimensions (Overall): 30.5 x 22.9 cm (12 x 9 in.) | 1 |
| 8 | Which art collection does this painting belong to? | Answered | Collection: Indian and Southeast Asian Art | 1 |
| 9 | Who funded the acquisition of this artwork? | Answered | Credit line: Edward L. Whittemore Fund | 1 |
| 10 | What is the object type of Gunakali Ragini? | Answered | Object type: Painting | 1 |

### Scene and interpretation

| # | Visitor question | Outcome | Response | PDF page |
|---:|---|---|---|---|
| 11 | What is the princess doing in the painting? | Answered | A princess sits on a throne under a canopy.<br>According to the verse at the top, she absentmindedly plucks flowers as she daydreams about lovemaking. | 1 |
| 12 | What is the companion holding above the princess's head? | Answered | Her companion holds the royal fly whisk above her head. | 1 |
| 13 | What is the princess thinking about according to the verse? | Answered | According to the verse at the top, she absentmindedly plucks flowers as she daydreams about lovemaking. | 1 |
| 14 | What is the woman below the princess holding? | Answered | Below, a woman holds an instrument, possibly referring to the musical compositions that were played for the viewers in accordance with the scene and mood of the verse. | 1 |
| 15 | Why might the woman holding the instrument be significant? | Answered | Below, a woman holds an instrument, possibly referring to the musical compositions that were played for the viewers in accordance with the scene and mood of the verse. | 1 |
| 16 | What kind of carpet are the two women sitting on? | Answered | The two women kneel on a carpet, which the artist has tilted up to a vertical plane, so its pattern of stylized water lilies on a bold orange ground surrounded by a green border with undulating flowering vines can be fully seen. | 1 |
| 17 | How has the artist positioned the carpet in the painting? | Answered | The two women kneel on a carpet, which the artist has tilted up to a vertical plane, so its pattern of stylized water lilies on a bold orange ground surrounded by a green border with undulating flowering vines can be fully seen. | 1 |
| 18 | What patterns and colors are used in the carpet's design? | Answered | The two women kneel on a carpet, which the artist has tilted up to a vertical plane, so its pattern of stylized water lilies on a bold orange ground surrounded by a green border with undulating flowering vines can be fully seen. | 1 |

### Historical and cultural context

| # | Visitor question | Outcome | Response | PDF page |
|---:|---|---|---|---|
| 19 | What is a Ragamala painting series? | Partial | Sets of paintings by royal court artists, such as the Ragamala series from which this page came, were made for sale, rather than for the private collection of the king.<br>The record does not define the series. | 1 |
| 20 | What does the curator's note say about the purpose of paintings created by royal court artists? | Answered | Sets of paintings by royal court artists, such as the Ragamala series from which this page came, were made for sale, rather than for the private collection of the king. | 1 |
| 21 | Who were these paintings primarily made for? | Partial | Sets of paintings by royal court artists, such as the Ragamala series from which this page came, were made for sale, rather than for the private collection of the king.<br>The record does not identify a particular group of buyers. | 1 |
| 22 | What does the verse associated with Gunakali Ragini describe? | Answered | The verse associated with Gunakali Ragini, a wintertime raga, states that the heroine “sets mandara flowers in a golden jar and seated, plucks them, with her mind fixed on love’s sport.” | 1 |
| 23 | Why is Gunakali Ragini associated with a wintertime raga? | Partial | The verse associated with Gunakali Ragini, a wintertime raga, states that the heroine “sets mandara flowers in a golden jar and seated, plucks them, with her mind fixed on love’s sport.”<br>The record does not explain the reason for this association. | 1 |
| 24 | What is the significance of music in the scene depicted in the painting? | Answered | Below, a woman holds an instrument, possibly referring to the musical compositions that were played for the viewers in accordance with the scene and mood of the verse. | 1 |

### Ownership and exhibitions

| # | Visitor question | Outcome | Response | PDF page |
|---:|---|---|---|---|
| 25 | Who owned Gunakali Ragini before the Cleveland Museum of Art? | Answered | Heeramaneck Galleries, New York, NY, sold to the Cleveland Museum of Art | 1 |
| 26 | Which gallery sold the painting to the Cleveland Museum of Art? | Answered | Heeramaneck Galleries, New York, NY, sold to the Cleveland Museum of Art | 1 |
| 27 | When did the Cleveland Museum of Art acquire this artwork? | Answered | 1952 | 1 |
| 28 | Which museum organized the Rajput Painting exhibition? | Answered | Rajput Painting. The Asia Society Museum, New York, NY (organizer) (November 30, 1960-January 22, 1961). | 1 |
| 29 | When was the Dance of the Gods exhibition held? | Answered | Dance of the Gods: Indian Art Inspired by Music. The Cleveland Museum of Art, Cleveland, OH (organizer) (September 24-December 8, 1996). | 1 |
| 30 | In which exhibition was Gunakali Ragini displayed during 2024? | Answered | Carpets and Canopies in Mughal India (Indian art rotation). The Cleveland Museum of Art, Cleveland, OH (organizer) (March 22-September 8, 2024). | 2 |
| 31 | When was the artwork displayed in gallery 245? | Answered | Main gallery rotation (gallery 245). The Cleveland Museum of Art, Cleveland, OH (November 2, 2015-April 4, 2016). | 2 |
| 32 | Name the exhibitions in which Gunakali Ragini appeared. | Answered | Rajput Painting. The Asia Society Museum, New York, NY (organizer) (November 30, 1960-January 22, 1961).<br>Dance of the Gods: Indian Art Inspired by Music. The Cleveland Museum of Art, Cleveland, OH (organizer) (September 24-December 8, 1996).<br>Carpets and Canopies in Mughal India (Indian art rotation). The Cleveland Museum of Art, Cleveland, OH (organizer) (March 22-September 8, 2024).<br>Main gallery rotation (gallery 245). The Cleveland Museum of Art, Cleveland, OH (November 2, 2015-April 4, 2016). | 1, 2 |

### Details absent from the record

| # | Visitor question | Outcome | Response | PDF page |
|---:|---|---|---|---|
| 33 | Who was the original artist who painted Gunakali Ragini? | Unavailable | Not found in artifact record. | — |
| 34 | What was the name of the princess depicted in the painting? | Unavailable | Not found in artifact record. | — |
| 35 | Who commissioned this artwork? | Unavailable | Not found in artifact record. | — |
| 36 | What was the exact selling price paid to Heeramaneck Galleries? | Unavailable | Not found in artifact record. | — |
| 37 | What musical instrument is the woman holding? | Unavailable | Not found in artifact record. | — |
| 38 | What are the exact musical notes of Gunakali Ragini? | Unavailable | Not found in artifact record. | — |
| 39 | What was the name of the king who owned this painting? | Unavailable | Not found in artifact record. | — |
| 40 | How many hours did the artist spend creating this painting? | Unavailable | Not found in artifact record. | — |

## Reproducing a request

Run this in PowerShell with the LAN app running. Substitute any question from the table and inspect the `result` event for the answer, citations, supported fields and validation. The `done` event reports the path and whether the vector database was queried.

```powershell
$body = @{
    artifact_id = 'CMA-131671'
    question = 'When was the artwork displayed in gallery 245?'
    language = 'en-US'
    input_mode = 'text'
} | ConvertTo-Json -Compress
Invoke-WebRequest -Method Post -Uri 'http://10.240.13.95:8000/api/chat' -ContentType 'application/json' -Body $body |
    Select-Object -ExpandProperty Content
```
