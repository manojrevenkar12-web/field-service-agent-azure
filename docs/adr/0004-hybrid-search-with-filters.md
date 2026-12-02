# 4. Hybrid search with filters on model, kind and status

Status: accepted

## Context
Error codes such as `E214` or `C40` are exact tokens that vector search alone misses, and service bulletins that a newer document
superseded carry old part numbers.

## Decision
Query Azure AI Search with keyword and vector together, semantic ranking on, and OData filters on machine model, document kind and
`status eq 'current'`. Keep superseded documents in the index for audit, never in agent results.

## Consequences
With filters, every cause is retrieved for every listed case. Plain vector search without filters finds the cause in about four
cases in ten and pushes work to the expert. The experiment's vector side is a hashed n-gram stand-in, so the hybrid-versus-keyword
comparison here understates real embeddings on paraphrased tickets.
