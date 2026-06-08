# 📄 Document Summarization & NLP Analysis Tool

A modern, full-stack web application that processes documents (PDF, DOCX, TXT), performs high-quality summarization (using local Hugging Face transformers or the Gemini API), extracts key semantic elements (keywords, entities, and topics), and persists results for logged-in users.

---

## 🛠️ Tech Stack

The project is structured as a decoupled client-server architecture:

### Frontend
- **Framework**: React 18 (TypeScript)
- **Build Tool**: Vite (extremely fast development server and optimized production builds)
- **Styling**: Tailwind CSS (for custom utility-first, modern UI design)
- **Routing**: React Router DOM (v6 client-side routing)
- **File Handling**: React Dropzone (seamless drag-and-drop uploads)
- **API Client**: Axios (for asynchronous HTTP communication with the backend)

### Backend
- **Framework**: FastAPI (high-performance async web framework built on Starlette and Pydantic)
- **ASGI Server**: Uvicorn
- **Database**: SQLite (managed asynchronously via `aiosqlite`)
- **ORM**: SQLAlchemy 2.0 (for asynchronous database session management and clean object relational mapping)
- **Migrations**: Alembic
- **Security & Auth**: JWT (JSON Web Tokens) with `python-jose` for signing and `passlib` (bcrypt) for password hashing
- **NLP & Processing**: 
  - `spacy` (advanced linguistic parsing, NER, and topic inference)
  - `transformers` & `torch` (local Hugging Face Seq2Seq model inference)
  - `google-genai` (optional Gemini 2.5 Flash cloud API integration)
- **Parsers**: `pdfplumber` (for structural PDF layout text extraction) and `python-docx` (for Word documents)
- **Exporting**: `fpdf2` (dynamically generates clean PDF reports of summaries)

---

## 🏗️ System Architecture

The workflow follows a standard tiered architecture. Below is the data flow and system architecture layout:

```mermaid
graph TD
    %% Frontend Components
    subgraph Frontend [React SPA - Vite + TS]
        UI[User Interface / Dashboard]
        UploadZone[React Dropzone]
        Auth[Auth Provider / JWT Storage]
    end

    %% Backend Components
    subgraph Backend [FastAPI Server]
        Router[API Router /api/v1]
        AuthService[Auth / JWT Validation]
        
        subgraph Services [Service Layer]
            DocProc[Document Processor]
            SummServ[Summarization Service]
            KWExtr[spaCy Keyword Extractor]
        end
        
        Parser_PDF[pdfplumber]
        Parser_Docx[python-docx]
    end

    %% External & Database Layers
    subgraph External [External API / Storage]
        Gemini[Gemini API Cloud]
        SQLite[(SQLite DB app.db)]
    end

    %% Interactions
    UI -->|1. Authenticate / Upload| Router
    Router --> AuthService
    Router -->|2. Send bytes| DocProc
    
    DocProc -->|Extract Text| Parser_PDF
    DocProc -->|Extract Text| Parser_Docx
    
    DocProc -->|3. Cleaned Text| Router
    Router -->|4. Request Summary| SummServ
    Router -->|5. Request NLP| KWExtr
    
    SummServ -->|Local Inference| LocalModel[sshleifer/distilbart-cnn-12-6]
    SummServ -->|Cloud Fallback / Option| Gemini
    
    Router -->|6. Save history| SQLite
    SQLite -.->|7. Fetch records| Router
    Router -->|8. Structured JSON| UI
```

---

## 🔄 Project Workflow

The processing of a document flows through the following lifecycle:

1. **User Session**: The user logs in or registers. The browser stores a JWT token in memory/local storage to authenticate subsequent requests.
2. **File Selection**: The user drags and drops a file (`.txt`, `.pdf`, or `.docx`) into the React Dropzone component.
3. **API Dispatch & Validation**:
   - The file is posted to the backend endpoint `/api/v1/documents/summarize`.
   - FastAPI validates the file size (capped at 20MB) and checks if the file extension is allowed.
4. **Text Extraction & Cleaning**:
   - **PDF**: `pdfplumber` opens the file bytes and extracts text character by character.
   - **DOCX**: `python-docx` parses paragraphs, combining them sequentially.
   - **TXT**: Decoded using UTF-8 (with fallbacks to UTF-16 and Latin-1).
   - **Normalization**: The raw text runs through a cleaning pipeline that strips control characters, collapses consecutive blank lines or spaces, and trims trailing whitespace.
5. **Summarization Engine**:
   - If configured for **Gemini** (with a valid API key), the clean text is sent to the Gemini 2.5 Flash model with custom prompts tailored to the requested summary length (Short, Medium, or Detailed).
   - If configured **Locally**, the system splits the text into chunks of 500 words with a 30-word overlap. Each chunk is summarized by our local Hugging Face model, and the individual summaries are merged and recursively summarized if necessary.
6. **Linguistic Processing**:
   - The clean text is sent to the spaCy NLP pipeline (`en_core_web_sm`) in a single pass.
   - **Keywords**: Noun chunks are scored by TF-IDF based on frequency and term length.
   - **Entities**: Named Entity Recognition (NER) extracts locations, people, organizations, dates, laws, etc.
   - **Topics**: The system infers primary topics based on entity label distribution and dominant noun-chunk lemma clusters.
7. **Storage & Feedback**: The extracted elements, metadata, and summary are committed to the SQLite database and returned as a structured JSON response to the React dashboard.
8. **Export**: The user can download the summary as a styled PDF generated in real-time on the server using `fpdf2`.

---

## 🚀 Performance Optimizations

To make local execution fast and memory-efficient on consumer laptops without a GPU, we implemented several performance improvements:

### 1. Swapping the Local Model
- **Earlier Model**: `facebook/bart-large-cnn`
- **Current Optimized Model**: `sshleifer/distilbart-cnn-12-6`
- **Why it was changed**:
  - The `bart-large-cnn` model is **1.6 GB** in size, which consumes huge amounts of disk space and RAM, causing severe loading delays and high hardware requirements.
  - **Inference Time**: Processing a single paragraph on a CPU with the large model took **8 to 30 seconds**, making interactive summaries frustratingly slow.
  - **DistilBART Alternative**: The `distilbart-cnn-12-6` model is 6x smaller (**~300 MB**) and runs **3 to 4x faster** (only **2 to 5 seconds** per text chunk) on standard CPUs, while retaining highly comparable summarization quality for articles and reports.

### 2. Greedy Decoding
In local Transformers inference, we set `num_beams=1` (greedy search) instead of beam search. Greedy decoding processes tokens one-by-one by choosing the highest probability token at each step. This runs **4x faster on CPU** and prevents CPU/memory spikes during generation.

### 3. Lazy Loading of AI Models
Instead of importing and loading PyTorch, spaCy, and Hugging Face models directly on backend startup (which would block the server boot process for 15+ seconds), all AI models are loaded **lazily on first use**. If a user only uses the Gemini API configuration or is performing simple database queries, the local neural weights are never initialized, saving system RAM.

### 4. Overlapping Chunk-based Processing
BART models have a hard input token limit of 1024 tokens (~700 words safe limit). Passing an entire book chapter directly to the model causes a runtime crash.
- We implement a sliding window chunking algorithm (`_split_into_chunks`) that splits text into **500-word blocks** with a **30-word overlap** (to preserve boundary contexts).
- Chunks are summarized separately, combined, and summarized once more to produce a cohesive overview of large documents without hitting Out-Of-Memory errors.

### 5. Single-Pass spaCy NLP Pipeline
Instead of running separate passes for keyword matching, entity recognition, and thematic clustering, the text is sent to the spaCy `nlp()` engine exactly **once**. All three extraction layers (keywords, NER tags, and topics) parse the resulting syntax tree, making the NLP step near-instantaneous.

---

## ⚠️ Known Limitations & Flaws (What cannot be summarized)

While the application supports a wide array of document formats, there are certain files it cannot process:

1. **Scanned PDFs and Images**
   - The application extracts text using `pdfplumber`, which reads embedded font characters. It does **not** have an Optical Character Recognition (OCR) engine (like Tesseract).
   - If you upload a PDF consisting of scanned pages, images, or pictures of text, the system will extract **0 characters of text** and fail with a validation/extraction error.
2. **Password-Protected / Encrypted PDFs**
   - Secured or password-protected PDF files cannot be decrypted or parsed by the extraction backend. They will raise a read permission error.
3. **Unsupported File Extensions**
   - Office formats other than `.docx` (such as PowerPoint `.pptx`, Excel spreadsheets `.xlsx`, or Rich Text `.rtf`) are rejected by the API layer.
4. **Files with Complex Canvas Layouts**
   - PDFs with non-standard layered layouts (such as CAD drawings, highly complex multi-column brochures, or files where letters are drawn as paths rather than characters) may yield disorganized or jumbled text strings, resulting in lower-quality summaries.
5. **Very Small / Empty Files**
   - Files with under 10 words or containing only blank spaces/control characters cannot be summarized. The system requires minimal prose to draw contextual logic.
6. **Maximum File Size**
   - Files larger than **20MB** are blocked at the request layer to prevent Denial of Service (DoS) situations and local memory crashes.

---

## 💻 Quick Start

### Prerequisites
- Python 3.10+
- Node.js (v18+)

### Backend Setup
1. Navigate to the `backend` directory.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Initialize the `.env` configuration file (copy from `.env.example` and supply a `SECRET_KEY`).
4. (Optional) Install the spaCy language model:
   ```bash
   python -m spacy download en_core_web_sm
   ```
5. Run the server:
   ```bash
   uvicorn app.main:app --reload
   ```

### Frontend Setup
1. Navigate to the `frontend` directory.
2. Install node packages:
   ```bash
   npm install
   ```
3. Launch the development server:
   ```bash
   npm run dev
   ```
4. Access the web client at `http://localhost:5173`.
