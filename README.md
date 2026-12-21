# NYC Justice Data Monitor (starter code)

Companion code for the "NYC Justice Data Monitor: build and launch guide".

Quick start (from this folder, with Python 3.12):

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    python -m pytest -q                # expect: 7 passed

Folders: pipeline/ (data scripts), site_builder/ (static website), app/ (Streamlit
explorer), tests/, .github/workflows/ (public-repo automation), archive-workflows/
(files for the private archive repository). See the guide for every step.

Data sources: NYC Open Data (NYPD, NYC Department of Correction), U.S. Census Bureau.
Publish aggregates only. Never commit data/raw/ to a public repository.
