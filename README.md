***

Subject: `DS314 - Generative AI` <br>
Made by: `Eleah Cabili & Kirsten Moog` <br>
Submitted to: `Sir Kein Jake Culanggo` <br>
***

<h1 align="center"> BantayBayan </h1>
<h4 align="center">A Public Infrastructure Transparency Chatbot: Meet Kireah! </h4>
    
<br>


BantayBayan helps Filipino citizens, students, researchers, and community groups access and understand government infrastructure project records. Its virtual assistant, **Kireah**, answers natural-language questions about budgets, contractors, locations, progress, and statuses and can answer in **English** (default), **Filipino**, and **Cebuano** depending on the user. <br><br>

**What Kireah can do:** <br>
-  Searches projects by contract ID, location, status, or topic using ChromaDB with a Parquet fallback (`search_projects`).
  - Summarizes project counts, total budget, and average budget by status and location (`summarize_projects`).
  - Compares two or more exact contract IDs side by side (`compare_projects`).
  - Flags missing fields and possible inconsistencies in project records (`check_record_discrepancies`).
  - Explains technical terms in simple language and points users to official sources for further checking.




<br>
This project aligns with **Sustainable Development Goal 16 (SDG 16): Peace, Justice, and Strong Institutions** by promoting public transparency and accountability. <br><br>

***

### Suggested Project/Repository Structure for this project when downloading:
```text
GENAI_ChatBot_Finals/
├── Data Inspection and Data Cleaning/
└── template/
    └── ds314-chatbot-starter/
        ├── .chroma_dpwh/
        │   ├── 1a256d68-2030-406c-b807-d10e1bc9f.../
        │   └── chroma.sqlite3
        ├── .venv/
        ├── agent/
        ├── knowledge/
        │   ├── .gitkeep
        │   ├── cleaned_dpwh.parquet
        │   ├── cleaned_dpwh.xls
        │   ├── data_dictionary.md
        │   ├── database.db
        │   ├── dpwh_transparency_data.parquet
        │   ├── official_sources.md
        │   ├── project_status_guide.md
        │   └── relevant_dataset_info.md
        ├── tools/
        ├── web/
        ├── .env
        ├── .gitignore
        ├── main.py
        └── requirements.txt
```
***
### Download the large dataset file and follow the structure above:
This is because some files are too large to be uploaded in the Github repository <br>
 [Download the files here](https://drive.google.com/drive/folders/1xFpFvhfV_zmrGo6iHx90v9GJzfsKHM4j?usp=sharing)


***
<h2 align="center"> Setting Up the Project </h2>

***
 ### Open powershell in the right directory
 ```powershell
cd template\ds314-chatbot-starter
```

### Create and activate the virtual environment (powershell)
```powershell 
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Install dependencies (powershell)
```powershell
python -m pip install -r requirements.txt
```

### Create .env file (add file in IDE)
```
# input here your api key to use for the chatbot
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.1-flash-lite

```

### Running the chatbot (powershell)
```powershell
python main.py
```
After running this in the powershell, wait until the uviron URL is printed. Copy the URL and paste it on your browser to use the chatbot. <br>
(e.g. http://127.0.0.1:8000)
<br>
<h4 align="center" style="font-weight:bold"> You can start chatting with Kireah now! </h4>

***

<h2 align="center"> Documentation Report </h2>

The 
[documentation report](https://docs.google.com/document/d/1-TJVUlzGihAE4g_aVcKn3NEUQ1YAD_kR/edit?usp=sharing&ouid=105414948115410705893&rtpof=true&sd=true) about the project

***

<h2 align="center"> Known Limitations </h2>

- Data completeness & timeliness: Answers depend strictly on the available DPWH dataset, which may be incomplete or outdated.
- No physical or legal verification: BantayBayan cannot verify whether a project is physically completed, assess construction quality, trace how public funds were actually used, or prove corruption/fraud from project records alone. Users should verify important findings through official government sources.
- Dependency compatibility: Newer tokenizers versions can raise AttributeError: 'tokenizers.Tokenizer' object has no attribute 'enable_truncation' with ChromaDB's default embedding function; pinning tokenizers<0.22 (or upgrading chromadb) resolves this.
- Parquet dependency: pyarrow is required to read .parquet files in knowledge/.
- Session memory: Chat history is kept in memory (up to 10 recent messages per browser session) and resets when the server restarts or a new conversation is started.
