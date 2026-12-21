"""Place next to .env and run using the project's .venv Python."""
import os, sys, socket, subprocess, time, re
from pathlib import Path
from contextlib import closing

def listening(host,port):
    try:
        with socket.create_connection((host,port),timeout=1):
            return True
    except OSError:
        return False

def start_service():
    if os.name != 'nt':
        return
    ps=str(Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe')
    cmd="Get-Service | Where-Object { $_.Name -match '^(MySQL|MariaDB)' } | ForEach-Object { Write-Output ($_.Name + ' ' + $_.Status) }"
    rows=subprocess.run([ps,'-NoProfile','-Command',cmd],capture_output=True,text=True).stdout.splitlines()
    choices=[]
    for row in rows:
        print(row)
        if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]* Stopped',row):
            choices.append(row.split()[0])
    if not choices:
        return
    name=input("Type the stopped service name for QuranBuddies to start it (e.g. MySQL80), or Enter to skip: ").strip()
    if name not in choices:
        return
    cmd=f"Start-Process -FilePath (Join-Path $env:SystemRoot 'System32/sc.exe') -Verb RunAs -ArgumentList 'start','{name}' -Wait"
    subprocess.run([ps,'-NoProfile','-Command',cmd])
    time.sleep(3)

def main():
    root=Path(__file__).resolve().parent
    os.chdir(root)
    if not (root/'backend/db.py').exists() or not (root/'.env').exists():
        sys.exit("Place this file in the original QuranBuddies folder alongside .env and backend.")
    from backend.db import get_db_connection
    import mysql.connector
    host=os.getenv('DB_HOST','127.0.0.1')
    schema=os.getenv('DB_NAME','')
    if host not in ('localhost','127.0.0.1','::1') or not schema:
        sys.exit("Check DB_HOST and DB_NAME in the project .env. This launcher supports local MySQL.")
    port=int(os.getenv('DB_PORT','3306'))
    ports=list(dict.fromkeys([port,3306,3307]))
    if any(p<1 or p>65535 for p in ports):
        sys.exit("Invalid DB_PORT.")
    print("Configured:",host,port,schema)
    if listening('127.0.0.1',5000):
        sys.exit("Port 5000 is busy. Stop the old Flask terminal with Ctrl+C before launching again.")
    selected=None
    while selected is None:
        for p in ports:
            if not listening(host,p):
                print("No listener on",p)
                continue
            if p!=port and input(f"Is port {p} your other local MySQL server? Type Y to try the existing login: ").strip().lower()!='y':
                continue
            os.environ['DB_PORT']=str(p)
            try:
                with closing(get_db_connection()) as db, closing(db.cursor()) as cur:
                    cur.execute("SELECT DATABASE()")
                    if cur.fetchone()[0]!=schema:
                        continue
                    cur.execute("SELECT 1 FROM dataset_record_provenance LIMIT 1")
                    if not cur.fetchone():
                        print("No provenance records on",p)
                        continue
                selected=p
                break
            except mysql.connector.Error as e:
                print("MySQL",p,"error",e.errno,{1045:'Check DB_USER and DB_PASSWORD',1049:'Schema missing on this server',1146:'Required table missing',1040:'Too many connections',2003:'Connection failed'}.get(e.errno,'Check MySQL service and logs'))
        if selected is None:
            print("If you use XAMPP, click Start beside MySQL in XAMPP. For a Windows service, choose S.")
            action=input("S = show services, R = retry, Enter = quit: ").strip().lower()
            if action=='s':
                start_service()
            elif action!='r':
                return
    print(f"Connected to {schema}. Using DB_PORT={selected} for this run.")
    from backend.app import app
    with app.test_client() as client:
        response=client.get('/api/quran/surahs/78/verses')
        data=response.get_json(silent=True) or {}
        count=len(data.get('verses') or [])
        print("Public Surah 78 request: HTTP",response.status_code,"verses:",count,"of 40")
        if response.status_code!=200 or not count:
            sys.exit("MySQL connected but the reader returned no verses. Check the backend log and public eligibility. No data changed.")
    print("Open http://127.0.0.1:5000/app/   Keep this terminal open.")
    app.run(host='127.0.0.1',port=5000,debug=False,use_reloader=False)

if __name__=='__main__':
    main()
