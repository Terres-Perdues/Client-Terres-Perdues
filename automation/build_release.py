"""Build a clean Windows installer and GitHub Release assets without modifying the source client."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GAME_EXE = '_Terres Perdues.exe'
REPO = 'Terres-Perdues/Client-Terres-Perdues'
GAME_HOST = 'jeu.terres-perdues.com'
OLD_SERVER_IP = '52.60.116.95'
DEFAULT_SOURCE = '.'
EXCLUDED_DIRS = {'desktop','logs','patch','profiles','journalLogs'.lower(),'mapscache','screenshots','.git'}
EXCLUDED_FILES = {'settings-local.json','usermarkers.usr','desktop.nwb','patchlog','ignore.lst'}
CONFIG_FILES = {'uo.cfg','uomax.cfg','uoreg.cfg','uoupg.cfg'}
PRIVATE_KEYS = {'password','filterpassword','acctid','nextloginkey','playername','defaultchar','clientlogin','cdromdatapath','username','account','savepassword','lastserverid'}

def excluded(rel):
    if any(part.lower() in EXCLUDED_DIRS for part in rel.parts[:-1]): return True
    name=rel.name.lower()
    return name in EXCLUDED_FILES or name.endswith(('.pdb','.log','.bak','.tmp'))

def clean_settings(path, game_dir, primary=False):
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    for key in list(data):
        if key.lower() in {'username','password','account','token','secret','profilespath','ultimaonlinedirectory','files_override'}: data[key]=''
        elif key.lower() in {'saveaccount','autologin'}: data[key]=False
    data['username']=''; data['password']=''; data['saveaccount']=False; data['autologin']=False
    data['ultimaonlinedirectory']=''; data['profilespath']=''
    # The public client uses the permanent hostname; private/local alternative profiles keep their endpoint.
    if primary or str(data.get('ip','')).strip() == OLD_SERVER_IP:
        data['ip']=GAME_HOST
    data['plugins']=[v for v in data.get('plugins',[]) or [] if isinstance(v,str) and not Path(v).is_absolute() and '..' not in Path(v).parts and (game_dir/v).is_file()]
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def clean_cfg(path):
    raw=path.read_bytes().decode('cp1252',errors='replace')
    lines=[]
    for line in raw.splitlines():
        m=re.match(r'^(\s*)([^=:\s]+)(\s*[:=]\s*)(.*)$',line)
        if m and m[2].lower() in PRIVATE_KEYS:
            line=m[1]+m[2]+m[3]+('off' if m[2].lower()=='savepassword' else '')
        lines.append(line)
    path.write_bytes(('\r\n'.join(lines)+'\r\n').encode('cp1252',errors='replace'))

def stage_client(source, stage, version):
    if not (source/GAME_EXE).is_file():
        inner=source/'Terres Perdues - Client'
        if (inner/GAME_EXE).is_file(): source=inner
        else: raise SystemExit('Le fichier '+GAME_EXE+' est introuvable dans la source.')
    stage.mkdir(parents=True,exist_ok=False)
    count=0
    for file in source.rglob('*'):
        if not file.is_file() or file.is_symlink(): continue
        rel=file.relative_to(source)
        if excluded(rel): continue
        dest=stage/rel; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(file,dest); count+=1
    for path in stage.rglob('settings.json'): clean_settings(path,path.parent,primary=(path == stage/'settings.json'))
    for path in stage.rglob('*.cfg'):
        if path.name.lower() in CONFIG_FILES: clean_cfg(path)
    exe_config=stage/'ClassicUO.exe.config'
    if exe_config.exists(): shutil.copy2(exe_config,stage/(GAME_EXE+'.config'))
    (stage/'client-version.txt').write_text(version+'\n',encoding='utf-8')
    print(f'Copie nettoyée : {count} fichiers.',flush=True)

def sha_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def make_zip(path, stage, names=None):
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for file in sorted(stage.rglob('*')):
            if file.is_file() and (names is None or file.relative_to(stage).as_posix() in names): z.write(file,file.relative_to(stage).as_posix())
    if path.stat().st_size >= 2*1024**3: raise SystemExit('Le paquet dépasse la limite par fichier GitHub Releases.')
    print(f'{path.name} : {path.stat().st_size/1024**2:.1f} Mo',flush=True)

def previous_index(path):
    files={}
    with zipfile.ZipFile(path) as z:
        version=z.read('client-version.txt').decode('utf-8-sig').strip()
        for item in z.infolist():
            if item.is_dir(): continue
            h=hashlib.sha256()
            with z.open(item) as f:
                for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
            files[item.filename]=h.hexdigest()
    return version,files

def compile_launcher(build_dir):
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if not csc.exists(): raise SystemExit('Compilateur .NET Framework introuvable.')
    exe=build_dir/'Terres Perdues - Lanceur.exe'
    refs=['System.dll','System.Core.dll','System.Drawing.dll','System.Windows.Forms.dll','System.Net.Http.dll','System.Web.Extensions.dll','System.IO.Compression.dll','System.IO.Compression.FileSystem.dll']
    cmd=[str(csc),'/nologo','/target:winexe','/optimize+','/platform:anycpu','/codepage:65001','/out:'+str(exe),'/win32icon:'+str(HERE/'TerresPerdues.ico')]+['/reference:'+r for r in refs]+[str(HERE/'Launcher.cs')]
    subprocess.run(cmd,check=True)
    return exe

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=Path(DEFAULT_SOURCE)); parser.add_argument('--version',required=True)
    parser.add_argument('--output',type=Path,required=True); parser.add_argument('--work',type=Path,required=True)
    parser.add_argument('--iscc',type=Path,required=True); parser.add_argument('--previous-zip',type=Path)
    parser.add_argument('--skip-installer',action='store_true'); parser.add_argument('--skip-release',action='store_true')
    a=parser.parse_args(); source=a.source.resolve(); work=a.work.resolve(); output=a.output.resolve()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:\.\d+)?',a.version): raise SystemExit('Version requise : X.Y.Z')
    work.mkdir(parents=True,exist_ok=False); output.mkdir(parents=True,exist_ok=True)
    game=work/'Game'; stage_client(source,game,a.version)
    launcher=compile_launcher(work); print('Lanceur compilé.',flush=True)
    if not a.skip_release:
        release=output/('Release-v'+a.version); release.mkdir(parents=True,exist_ok=False)
        full=release/'client-full.zip'; make_zip(full,game)
        manifest={'version':a.version,'full':{'name':full.name,'sha256':sha_file(full)}}
        if a.previous_zip:
            old_version,old=previous_index(a.previous_zip)
            if tuple(map(int,a.version.split('.')))<=tuple(map(int,old_version.split('.'))): raise SystemExit('La nouvelle version doit être supérieure à la version précédente.')
            new={p.relative_to(game).as_posix():sha_file(p) for p in game.rglob('*') if p.is_file()}
            changed={name for name,sha in new.items() if old.get(name)!=sha}; deleted=sorted(set(old)-set(new))
            patch=release/'client-patch.zip'; make_zip(patch,game,changed)
            manifest['patch']={'name':patch.name,'sha256':sha_file(patch),'from':old_version,'delete':deleted}
        (release/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    if not a.skip_installer:
        # Keep the download name stable, but retain each version in its own directory.
        installer_output=release if not a.skip_release else output/('Installateur-v'+a.version)
        if a.skip_release: installer_output.mkdir(parents=True,exist_ok=False)
        subprocess.run([str(a.iscc.resolve()),'/DGameSource='+str(game),'/DLauncherExe='+str(launcher),'/DVersion='+a.version,'/O'+str(installer_output),str(HERE/'Installer.iss')],check=True)
    print('Construction terminée.',flush=True)

if __name__=='__main__': main()
