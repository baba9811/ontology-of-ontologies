---
type: property
id: authors
comment: "출처의 저자 — 공개 저작물의 저자명만"
iri: "dcterms:creator"
listIri: "bibo:authorList"
---

저자마다 `dcterms:creator` 하나, 그리고 노트에 적힌 순서 그대로 [BIBO](../../references/standards/bibo.md) 의 `bibo:authorList` 아래 `rdf:Seq` 하나 — `rdf:_1` 이 제1저자. [RDF Schema 1.1](../../references/standards/w3c-rdf-schema-1-1.md) §5.1.3: `rdf:Seq` 는 멤버 번호 순서가 의미 있음을 나타냄. 같은 성의 저자도 Seq 에는 따로 남음.
