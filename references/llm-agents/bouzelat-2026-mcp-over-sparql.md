---
type:
  - "[[Reference]]"
  - "[[Paper]]"
id: bouzelat-2026-mcp-over-sparql
title: "MCP-over-SPARQL: Giving AI the tools to query knowledge graphs"
url: https://ceur-ws.org/Vol-4293/paper15.pdf
tier: secondary
verified: true
checked: 2026-12-02
authors:
  - "Bouzelat"
  - "Francart"
  - "Dahamna"
  - "Disson"
  - "Lelong"
  - "Letord"
  - "Darmoni"
year: 2026
tags:
  - reference
  - llm-agents
  - sparql
subject:
  - "[[kg-question-answering]]"
uses:
  - "[[mcp]]"
  - "[[sparql]]"
  - "[[shacl]]"
  - "[[large-language-model]]"
  - "[[rdf]]"
cites:
  - "[[kinjo-2026-togomcp]]"
  - "[[w3c-shacl]]"
  - "[[w3c-shacl-1-2-core]]"
  - "[[w3c-sparql-1-1-query]]"
---

SHACL 명세로 구동되는 MCP 서버 데모(SEMANTiCS 2026 포스터·데모). schema_overview·discover_nodeshapes·get_few_shots·reconcile_entities·query_sparql 도구로 스키마 추측을 줄임.
정량 평가 없음, 한계로 서버 미사용(웹 검색·자체 지식)·URI 조회 도구 우회 관찰(§4).

[원문](https://ceur-ws.org/Vol-4293/paper15.pdf) — CEUR 포스터·데모 논문.

사용 근거(원문): "MCP-over-SPARQL, a Model Context Protocol server that provides tools" · "The server connects an MCP-capable AI client to a SPARQL endpoint" · "the detailed knowledge graph structure from a SHACL specification" · "manually designed in a spreadsheet, which is then converted into RDF"
