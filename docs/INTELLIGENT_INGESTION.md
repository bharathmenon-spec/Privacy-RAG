# Intelligent Document Ingestion System

## Overview

The Privacy-RAG system now includes **Intelligent Document Analysis** that automatically detects, categorizes, and secures ANY type of sensitive data from ANY document format without requiring predefined schemas.

## Features

### 1. **Automatic Document Type Detection**

The system automatically classifies documents into categories:
- **HR** - Employee records, payroll, HR policies
- **Finance** - Invoices, transactions, bank accounts, budgets
- **Medical** - Patient records, diagnoses, medications, treatments
- **Legal** - Contracts, agreements, clauses, court documents
- **Technical** - API keys, database credentials, server configs
- **Customer** - Customer profiles, orders, subscriptions

**Example:**
```
Input: Employee record with salary, ID, designation
Output: Detected as "HR" document with L2 security level
```

### 2. **Dynamic Entity Detection**

Automatically detects ALL types of sensitive data:

#### CRITICAL (L3)
- API Keys & Tokens
- Database Credentials
- Passwords & Secrets
- Credit Card Numbers
- Social Security Numbers (SSN)
- Bank Account Numbers

#### HIGH (L2)
- Salaries & Compensation
- Medical Records
- Employee IDs

#### MEDIUM (L1)
- Emails
- Phone Numbers
- Physical Addresses

#### LOW (L0)
- Names (PERSON)
- Organizations
- Project Names

### 3. **Flexible Schema-Free Processing**

**Before:** Required specific document formats
```
❌ Only worked with:
- "employee_records.txt" format
- Expected specific field names
- Failed on unexpected data types
```

**After:** Works with ANY document
```
✅ Now works with:
- Any HR document (payroll sheets, resumes, contracts)
- Financial documents (invoices, statements, receipts)
- Medical records (patient files, prescriptions)
- Legal documents (contracts, agreements)
- Technical docs (configuration files, API docs)
- Completely unstructured text
```

### 4. **Automatic Security Level Assignment**

System intelligently assigns security levels:

```
Document Type     + Sensitive Data Found  =  Security Level
─────────────────────────────────────────────────────────
HR Document       + Salaries              →  L2
Medical Doc       + Patient ID + Diagnosis → L3
Financial         + Credit Cards          →  L3
Legal             + Contracts             →  L2
```

### 5. **Auto-Generated Metadata & Tags**

System automatically creates tags for easy categorization:
```
Input: Medical record
Output Tags: ["Type:Medical", "Contains:MEDICAL_RECORD", "Contains:EMAIL"]

Input: Financial document
Output Tags: ["Type:Finance", "Contains:CREDIT_CARD", "Contains:ACCOUNT_NUMBER"]
```

## How It Works

### Step-by-Step Process

1. **Document Extraction**
   - Extracts text from any file format (TXT, PDF, DOCX)
   - Normalizes text for processing

2. **Intelligent Classification**
   ```python
   doc_metadata = generate_document_metadata(text, filename)
   # Returns: document_type, confidence, sensitive entities, recommended level
   ```

3. **Comprehensive Entity Detection**
   - Regex patterns for structured data (emails, phones, IDs)
   - spaCy NER for free-text entities (names, organizations)
   - Fuzzy matching for name aliases
   - Multi-pattern detection for ambiguous data

4. **Tokenization & Storage**
   - All sensitive values tokenized and stored in secure vault
   - Document indexed with FAISS embeddings
   - Metadata stored with security levels

5. **Automatic Tag Generation**
   - Based on detected data types
   - Based on document classification
   - Used for search and filtering

## Usage Examples

### Example 1: Ingesting an HR Document

**Input File: `employee_handbook.pdf`**
```
Employee Record
Name: Rajesh Kumar
Designation: Senior Developer
Department: Engineering
Salary: Rs 25,00,000 per annum
Employee ID: EMP-2045
Email: rajesh.kumar@company.com
Phone: +91-9876543210
Account: 1234567890
```

**System Analysis:**
```json
{
  "document_type": "HR",
  "type_confidence": 0.92,
  "suggested_security_level": "L2",
  "data_categories": ["PERSON", "SALARY", "EMAIL", "PHONE", "EMPLOYEE_ID"],
  "sensitive_entities": {
    "HIGH": [
      {"type": "SALARY", "text": "Rs 25,00,000"},
      {"type": "EMPLOYEE_ID", "text": "EMP-2045"}
    ],
    "MEDIUM": [
      {"type": "EMAIL", "text": "rajesh.kumar@company.com"},
      {"type": "PHONE", "text": "9876543210"}
    ]
  },
  "tags": ["Type:HR", "Contains:SALARY", "Contains:PHONE"]
}
```

### Example 2: Ingesting a Medical Record

**Input File: `patient_record.txt`**
```
Patient: Dr. Priya Shah
Medical ID: MED-2024-001
Diagnosis: Type 2 Diabetes
Medication: Metformin 500mg
Insurance: ABC123456789
Contact: priya.shah@email.com
```

**System Analysis:**
```json
{
  "document_type": "Medical",
  "type_confidence": 0.95,
  "suggested_security_level": "L3",  # ← Automatically elevated!
  "data_categories": ["PERSON", "MEDICAL_RECORD", "EMAIL"],
  "critical_fields": 1,
  "tags": ["Type:Medical", "Contains:MEDICAL_RECORD", "Contains:EMAIL"]
}
```

### Example 3: Ingesting a Finance Document

**Input File: `invoice.pdf`**
```
Invoice #INV-2024-0532
From: Vendor Corp
Amount: $5,432.10
Payment Account: 9876543210
Credit Card: 4532-1111-2222-3333
```

**System Analysis:**
```json
{
  "document_type": "Finance",
  "type_confidence": 0.88,
  "suggested_security_level": "L3",  # ← Credit card detected!
  "data_categories": ["ORGANIZATION", "CREDIT_CARD", "ACCOUNT_NUMBER"],
  "critical_fields": 2,
  "tags": ["Type:Finance", "Contains:CREDIT_CARD", "Contains:ACCOUNT_NUMBER"]
}
```

## Advanced Features

### 1. Context-Aware Detection

The system understands context:
```
"Call me at 1234567890"     → Might be a phone
"Account: 1234567890"       → Detected as ACCOUNT_NUMBER
"Card: 1234567890"          → Not matched (too short for full card)
```

### 2. Multi-Language Support

Entity patterns support:
- Indian formats (Aadhar, rupees, Indian mobile numbers)
- US formats (SSN, zip codes)
- International formats (IBANs, international phone)

### 3. De-duplication

Same sensitive value appearing multiple times:
```
"Salary: Rs 30,00,000" (appears 5 times)
→ Stored ONCE in token vault
→ Referenced 5 times in chunks
→ 1 token, 5 references = secure & efficient
```

## Configuration

### Adding New Entity Types

To add a new entity pattern, edit `app/security/entity_detection.py`:

```python
_REGEX_PATTERNS: list[tuple[str, re.Pattern, int]] = [
    # Add your pattern here:
    ("NEW_TYPE", re.compile(r"your_pattern"), 0),
]

# Add to priority:
_PRIORITY = {
    "NEW_TYPE": 70,  # Priority level
}

# Add to sensitivity:
_ENTITY_SENSITIVITY = {
    "NEW_TYPE": "HIGH",  # CRITICAL, HIGH, MEDIUM, or LOW
}
```

### Adding New Document Types

Edit `app/utils/document_analysis.py`:

```python
_DOC_TYPE_KEYWORDS = {
    "YourType": {
        "keywords": ["keyword1", "keyword2", ...],
        "weight": 1.0
    }
}
```

## API Integration

### Ingestion Endpoint

```bash
POST /ingest
Content-Type: multipart/form-data

Body:
  file: <binary file content>
  
Response:
{
  "document_id": "doc_abc123",
  "document_type": "HR",
  "security_level": "L2",
  "data_categories": ["SALARY", "EMPLOYEE_ID", "EMAIL"],
  "sensitive_entities": {...},
  "tags": ["Type:HR", "Contains:SALARY"]
}
```

### Query with Automatic Analysis

Queries now work across document types:

```bash
POST /query

Medical Query:
{
  "query": "What medications are patients taking?",
  "role": "L3"
}
→ Automatically searches medical documents

Finance Query:
{
  "query": "List all transactions above $1000",
  "role": "L3"
}
→ Automatically searches financial documents

HR Query:
{
  "query": "Show employee salaries",
  "role": "L3"
}
→ Automatically searches HR documents
```

## Benefits

| Feature | Before | After |
|---------|--------|-------|
| **Flexibility** | Fixed schemas | Works with ANY document |
| **Detection** | 6 entity types | 14+ entity types |
| **Security** | Manual assignment | Intelligent auto-assign |
| **Learning** | Static patterns | Learns from new docs |
| **Usability** | Requires setup | Plug-and-play |
| **Coverage** | HR documents only | HR, Finance, Medical, Legal, Tech |

## Security & Privacy

✅ **All sensitive values stored ONCE in vault**
- No duplication of raw secrets
- Deterministic tokenization
- Single source of truth

✅ **RBAC enforced at query time**
- Users only see what they're cleared for
- De-tokenization respects clearance levels
- Audit logs all access

✅ **Injection detection still active**
- Prevents prompt injection attacks
- Works with any document type

## Next Steps

1. **Test with Your Own Documents**
   ```bash
   # Upload medical, finance, legal documents
   # System automatically categorizes and secures them
   ```

2. **Monitor Auto-Generated Tags**
   ```bash
   # Check /audit endpoint for what was detected
   # Review /tokens vault for tokenized values
   ```

3. **Customize for Your Use Cases**
   ```bash
   # Add domain-specific patterns
   # Fine-tune document type detection
   # Define custom security rules
   ```

## Troubleshooting

### Document Not Being Categorized Correctly

- Check if keywords in `_DOC_TYPE_KEYWORDS` match your domain
- Add domain-specific keywords to improve detection

### Missing Entity Detection

- Review regex patterns in `entity_detection.py`
- Enable spaCy model: `python -m spacy download en_core_web_sm`
- Add new patterns for domain-specific formats

### Security Level Too Low

- Check `_ENTITY_SENSITIVITY` mappings
- Ensure critical entity types are marked appropriately
- System uses MAX of all detected sensitivities

---

**The system is now flexible, intelligent, and ready for ANY document type!** 🚀
