#!/usr/bin/env python3
import sys
sys.path.insert(0, '.')

from app.storage.database import get_db
from app.services.ingestion_service import ingest_document
from app.retrieval.vector_store import get_vector_store

# Check database
db = get_db()
stats = db.stats()
print('📊 Current Database State:')
print(f'  Documents: {stats["documents"]}')
print(f'  Chunks: {stats["chunks"]}')
print(f'  Tokens: {stats["tokens"]}')
print()

# Check FAISS vector store
vs = get_vector_store()
print(f'🔍 Vector Store State:')
print(f'  Vectors indexed: {vs.size}')
print()

# Try ingesting updated file
print('🔄 Attempting to ingest updated employee_records.txt...')
try:
    with open('data/sample_docs/employee_records.txt', 'rb') as f:
        content = f.read()
    
    result = ingest_document('employee_records.txt', content)
    
    print(f'✅ Ingestion successful!')
    print(f'  Document ID: {result["document_id"]}')
    print(f'  Chunks created: {result["chunk_count"]}')
    print(f'  Entities detected: {result["unique_entities"]}')
    print()
    
    # Check chunks for Rahul
    print('🔍 Checking if Rahul appears in chunks...')
    chunks = result.get("chunks", [])
    
    rahul_found = False
    for i, chunk in enumerate(chunks):
        chunk_text = chunk.get("text", "") if isinstance(chunk, dict) else str(chunk)
        if 'Rahul' in chunk_text or '10,00,000' in chunk_text:
            rahul_found = True
            print(f'  ✓ Chunk {i}: Found Rahul/salary reference')
            print(f'    {chunk_text[:200]}...')
    
    if not rahul_found:
        print('  ❌ WARNING: Rahul NOT found in any chunks!')
        print(f'  Total chunks: {len(chunks)}')
        if chunks:
            first = chunks[0].get("text", "") if isinstance(chunks[0], dict) else str(chunks[0])
            print(f'  First chunk preview: {first[:200]}...')
        
except Exception as e:
    print(f'❌ Ingestion failed: {e}')
    import traceback
    traceback.print_exc()
