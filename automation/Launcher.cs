using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace TerresPerdues {
  static class Program {
    [STAThread] static void Main(string[] args) {
      string root = AppDomain.CurrentDomain.BaseDirectory;
      if (args.Length == 2 && args[0] == "--test-package") {
        try { Updater.Extract(args[1], Path.Combine(root, "test-extraction")); Environment.ExitCode = 0; }
        catch { Environment.ExitCode = 1; }
        return;
      }
      bool acquired;
      using (var mutex = new Mutex(true, "Local\\TerresPerduesLauncherV1", out acquired)) {
        if (!acquired) { MessageBox.Show("Le lanceur est déjà ouvert.", "Terres Perdues"); return; }
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new Launcher(root));
      }
    }
  }
  sealed class Launcher : Form {
    readonly string root;
    readonly Label status = new Label(), version = new Label(), detail = new Label();
    readonly ProgressBar progress = new ProgressBar();
    readonly Button play = new Button(), retry = new Button();
    bool busy;
    public Launcher(string rootDir) {
      root = rootDir; Text = "Terres Perdues — Lanceur"; ClientSize = new Size(555, 320);
      FormBorderStyle = FormBorderStyle.FixedDialog; MaximizeBox = false; StartPosition = FormStartPosition.CenterScreen;
      BackColor = Color.FromArgb(24, 30, 28); ForeColor = Color.FromArgb(233, 234, 224);
      Font = new Font("Segoe UI", 10); try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
      var title = new Label { Text = "TERRES PERDUES", Font = new Font("Georgia", 25, FontStyle.Bold), ForeColor = Color.FromArgb(216, 190, 126), Location = new Point(28, 24), Size = new Size(500, 44) };
      version.Location = new Point(31, 76); version.Size = new Size(495, 23); version.ForeColor = Color.FromArgb(160, 178, 166);
      var rule = new Panel { BackColor = Color.FromArgb(70, 89, 75), Location = new Point(30, 110), Size = new Size(495, 1) };
      status.Location = new Point(30, 131); status.Size = new Size(495, 43); status.Font = new Font("Segoe UI", 12, FontStyle.Bold);
      detail.Location = new Point(30, 176); detail.Size = new Size(495, 46); detail.ForeColor = Color.FromArgb(172, 183, 176);
      progress.Location = new Point(30, 229); progress.Size = new Size(495, 13); progress.Style = ProgressBarStyle.Marquee;
      StyleButton(play, "Jouer", 280, true); StyleButton(retry, "Réessayer", 30, false);
      play.Click += delegate { LaunchGame(); }; retry.Click += async delegate { await Check(); };
      Controls.AddRange(new Control[] { title, version, rule, status, detail, progress, retry, play });
      Shown += async delegate { await Check(); };
      FormClosing += delegate(object sender, FormClosingEventArgs e) { if (busy) { e.Cancel = true; MessageBox.Show("Veuillez attendre la fin de l’opération.", Text); } };
    }
    void StyleButton(Button b, string caption, int x, bool primary) {
      b.Text = caption; b.Location = new Point(x, 264); b.Size = new Size(245, 36); b.FlatStyle = FlatStyle.Flat;
      b.FlatAppearance.BorderColor = Color.FromArgb(102, 124, 108); b.BackColor = primary ? Color.FromArgb(76, 111, 83) : Color.FromArgb(38, 48, 42);
      b.ForeColor = Color.White; b.Font = new Font("Segoe UI", 10, FontStyle.Bold); b.Enabled = false;
    }
    void Report(string message, int pct) {
      if (IsDisposed) return;
      if (InvokeRequired) { BeginInvoke(new Action<string,int>(Report), message, pct); return; }
      detail.Text = message; progress.Style = pct < 0 ? ProgressBarStyle.Marquee : ProgressBarStyle.Continuous;
      if (pct >= 0) progress.Value = Math.Max(0, Math.Min(100, pct));
    }
    async Task Check() {
      if (busy) return; busy = true; retry.Enabled = play.Enabled = false;
      status.Text = "Vérification des mises à jour…"; Report("Connexion à GitHub.", -1);
      version.Text = "Version installée : " + Updater.ReadVersion(Path.Combine(root,"Game"));
      try {
        await Task.Run(() => new Updater(root, Report).CheckAndUpdate());
        version.Text = "Version installée : " + Updater.ReadVersion(Path.Combine(root,"Game"));
        status.Text = "Le jeu est à jour."; Report("Lancement de Terres Perdues…", 100);
        busy = false; await Task.Delay(650); if (!IsDisposed) LaunchGame();
      } catch (Exception ex) {
        busy = false; retry.Enabled = true; play.Enabled = File.Exists(Path.Combine(root,"Game",Updater.GameExe));
        status.Text = "Vérification non terminée"; Report(ex.Message, 0);
        play.Text = "Jouer sans mise à jour";
        Updater.Log(root, ex);
      }
    }
    void LaunchGame() {
      if (busy) return;
      try {
        string game = Path.Combine(root,"Game"); Updater.Recover(root);
        if (Updater.GameRunning()) throw new IOException("Le jeu est déjà ouvert.");
        Updater.PrepareSettings(game);
        using (var started = Process.Start(new ProcessStartInfo(Path.Combine(game,Updater.GameExe)) { WorkingDirectory = game, UseShellExecute = false })) { }
        Updater.OpenStatusPage(root, info => { using (var browser = Process.Start(info)) { } });
        Close();
      } catch (Exception ex) { status.Text = "Impossible de lancer le jeu"; detail.Text = ex.Message; retry.Enabled = true; play.Enabled = true; Updater.Log(root, ex); }
    }
  }
  sealed class Release { public string tag_name {get;set;} public bool draft {get;set;} public bool prerelease {get;set;} public Asset[] assets {get;set;} }
  sealed class Asset { public string name {get;set;} public string browser_download_url {get;set;} public long size {get;set;} }
  sealed class Package { public string name {get;set;} public string sha256 {get;set;} public string from {get;set;} public string[] delete {get;set;} }
  sealed class Manifest { public string version {get;set;} public Package full {get;set;} public Package patch {get;set;} }
  sealed class Updater {
    public const string GameExe = "_Terres Perdues.exe";
    public const string Repository = "Terres-Perdues/Client-Terres-Perdues";
    public const string GameHost = "jeu.terres-perdues.com";
    public const string StatusPageUrl = "https://statut.terres-perdues.com/";
    public const string OldServerIp = "52.60.116.95";
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 4 * 1024 * 1024, RecursionLimit = 80 };
    static readonly string[] Mutable = { "settings.json", "CUO/settings.json", "ClassicUO/settings.json", "Uo.cfg", "Uomax.cfg", "Uoreg.cfg", "Uoupg.cfg", "Desktop", "Logs", "Data/Profiles", "Data/Client/JournalLogs", "Data/Client/MapsCache", "Data/Client/Screenshots", "Data/Client/userMarkers.usr", "ClassicUO/Data/Profiles", "ClassicUO/Logs", "ClassicUO/Data/Client/JournalLogs", "ClassicUO/Data/Client/MapsCache", "ClassicUO/Data/Client/Screenshots", "ClassicUO/Data/Client/userMarkers.usr" };
    readonly string root; readonly Action<string,int> report;
    public Updater(string rootDir, Action<string,int> callback) { root = rootDir; report = callback; }
    public static string ReadVersion(string path) { string f = Path.Combine(path,"client-version.txt"); return File.Exists(f) ? File.ReadAllText(f).Trim() : "0.0.0"; }
    static Version ParseVersion(string s) { Version v; if (!Version.TryParse((s ?? "").TrimStart('v','V'),out v)) throw new InvalidDataException("Numéro de version invalide."); return v; }
    public static bool GameRunning() { return Process.GetProcessesByName(Path.GetFileNameWithoutExtension(GameExe)).Any(p => {p.Dispose(); return true;}); }
    public static void Log(string root, Exception e) { try { File.AppendAllText(Path.Combine(root,"launcher.log"), DateTime.UtcNow.ToString("o")+" "+e.GetType().Name+": "+e.Message+Environment.NewLine); } catch {} }
    // The browser is optional: a missing browser or offline status page must not block the game.
    public static void OpenStatusPage(string root, Action<ProcessStartInfo> start) {
      try { start(new ProcessStartInfo(StatusPageUrl) { UseShellExecute = true }); }
      catch (Exception ex) { Log(root, ex); }
    }
    public static void Recover(string root) {
      string game = Path.Combine(root,"Game"), backup = Path.Combine(root,"Game.previous");
      if (!Directory.Exists(game) && Directory.Exists(backup)) Directory.Move(backup,game);
    }
    public static void PrepareSettings(string game) {
      string file = Path.Combine(game,"settings.json");
      var obj = File.Exists(file) ? Json.Deserialize<Dictionary<string,object>>(File.ReadAllText(file)) : new Dictionary<string,object>();
      obj["ultimaonlinedirectory"] = game; obj["profilespath"] = "";
      // Migrate existing installations without touching credentials, preferences, or custom server endpoints.
      object ip;
      if (!obj.TryGetValue("ip", out ip) || String.IsNullOrWhiteSpace(Convert.ToString(ip)) || Convert.ToString(ip).Trim() == OldServerIp) obj["ip"] = GameHost;
      if (!obj.ContainsKey("port")) obj["port"] = 2593;
      File.WriteAllText(file, Json.Serialize(obj), new UTF8Encoding(false));
    }
    static bool Allowed(Uri uri) {
      return uri != null && uri.Scheme == "https" && (uri.Host == "api.github.com" || uri.Host == "github.com" || uri.Host == "release-assets.githubusercontent.com" || uri.Host == "objects.githubusercontent.com" || uri.Host == "github-releases.githubusercontent.com");
    }
    static HttpResponseMessage Get(HttpClient http, Uri uri) {
      for (int i=0;i<8;i++) {
        if (!Allowed(uri)) throw new InvalidDataException("Adresse de téléchargement non autorisée.");
        var result = http.GetAsync(uri,HttpCompletionOption.ResponseHeadersRead).GetAwaiter().GetResult();
        int code=(int)result.StatusCode;
        if (code >= 300 && code < 400 && result.Headers.Location != null) { var next = result.Headers.Location; result.Dispose(); uri = next.IsAbsoluteUri ? next : new Uri(uri,next); continue; }
        if (!result.IsSuccessStatusCode) { result.Dispose(); if (code == 404) throw new IOException("Aucune version publiée sur GitHub pour le moment."); throw new IOException("GitHub indisponible (HTTP "+code+")."); }
        return result;
      }
      throw new IOException("Trop de redirections GitHub.");
    }
    static string TextGet(HttpClient http, Uri uri) {
      using(var res = Get(http,uri)) using(var stream = res.Content.ReadAsStreamAsync().GetAwaiter().GetResult()) using(var mem = new MemoryStream()) {
        var buffer=new byte[8192]; int n; while ((n=stream.Read(buffer,0,buffer.Length))>0) { if(mem.Length+n>4*1024*1024) throw new InvalidDataException("Métadonnées trop volumineuses."); mem.Write(buffer,0,n); } return Encoding.UTF8.GetString(mem.ToArray());
      }
    }
    static Asset FindAsset(Release release, string name) {
      if (release.assets == null || string.IsNullOrEmpty(name) || name.IndexOfAny(new[]{'/','\\',':'}) >= 0) throw new InvalidDataException("Paquet absent.");
      var asset = release.assets.SingleOrDefault(a => a.name == name);
      if (asset == null) throw new InvalidDataException("Fichier GitHub manquant : "+name);
      var uri = new Uri(asset.browser_download_url);
      string prefix = "/"+Repository+"/releases/download/";
      if (uri.Host != "github.com" || !Allowed(uri) || !uri.AbsolutePath.StartsWith(prefix,StringComparison.OrdinalIgnoreCase) || !uri.AbsolutePath.EndsWith("/"+name,StringComparison.Ordinal)) throw new InvalidDataException("Fichier GitHub hors du dépôt autorisé.");
      return asset;
    }
    void Download(HttpClient http, Asset asset, string path, string expected) {
      if (expected == null || expected.Length != 64 || !expected.All(Uri.IsHexDigit)) throw new InvalidDataException("Empreinte SHA-256 invalide.");
      using(var r=Get(http,new Uri(asset.browser_download_url))) using(var input=r.Content.ReadAsStreamAsync().GetAwaiter().GetResult()) using(var output=File.Create(path)) {
        byte[] buf=new byte[131072]; long total=0, size=asset.size; int n, last=-1;
        while((n=input.Read(buf,0,buf.Length))>0) { output.Write(buf,0,n); total+=n; if(total>2L*1024*1024*1024 || (size>0 && total>size)) throw new InvalidDataException("Taille de téléchargement invalide."); int pct=size>0?(int)(total*100/size):-1; if(pct!=last) { report("Téléchargement : "+(total/1048576)+" Mo",pct); last=pct; } }
        if(size>0 && total!=size) throw new IOException("Téléchargement incomplet.");
      }
      report("Vérification de l’intégrité…",-1);
      using(var sha=SHA256.Create()) using(var f=File.OpenRead(path)) { string actual=BitConverter.ToString(sha.ComputeHash(f)).Replace("-",""); if(!actual.Equals(expected,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("La vérification SHA-256 a échoué. Le jeu installé est conservé."); }
    }
    static string SafePath(string root, string name) {
      name=name.Replace('\\','/'); if (name.StartsWith("/") || name.IndexOf(':')>=0 || name.Split('/').Any(s=>s==".."||s=="."||s.TrimEnd(' ','.')!=s)) throw new InvalidDataException("Chemin de paquet invalide.");
      string full=Path.GetFullPath(Path.Combine(root,name.Replace('/',Path.DirectorySeparatorChar))); string prefix=Path.GetFullPath(root).TrimEnd('\\','/')+Path.DirectorySeparatorChar;
      if(!full.StartsWith(prefix,StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("Chemin hors du dossier de jeu."); return full;
    }
    public static void Extract(string zip, string stage) {
      Directory.CreateDirectory(stage); var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase); long total=0;
      using(var archive=ZipFile.OpenRead(zip)) foreach(var e in archive.Entries) {
        string name=e.FullName.Replace('\\','/'); if (name.EndsWith("/")) { if(name.Length>1) Directory.CreateDirectory(SafePath(stage,name.TrimEnd('/'))); continue; }
        string path=SafePath(stage,name); if(!seen.Add(path)) throw new InvalidDataException("Fichier en double dans le paquet."); total+=e.Length; if(total>8L*1024*1024*1024) throw new InvalidDataException("Paquet décompressé trop volumineux.");
        Directory.CreateDirectory(Path.GetDirectoryName(path)); using(var input=e.Open()) using(var output=File.Create(path)) input.CopyTo(output);
      }
    }
    static void CopyTree(string from, string to) {
      if(!Directory.Exists(from)) return; Directory.CreateDirectory(to);
      foreach(var f in Directory.GetFiles(from)) { if((File.GetAttributes(f)&FileAttributes.ReparsePoint)!=0) continue; File.Copy(f,Path.Combine(to,Path.GetFileName(f)),true); }
      foreach(var d in Directory.GetDirectories(from)) { if((File.GetAttributes(d)&FileAttributes.ReparsePoint)!=0) continue; CopyTree(d,Path.Combine(to,Path.GetFileName(d))); }
    }
    static bool IsMutable(string path) { path=path.Replace('\\','/'); return Mutable.Any(m=>path.Equals(m,StringComparison.OrdinalIgnoreCase)||path.StartsWith(m+"/",StringComparison.OrdinalIgnoreCase)); }
    static void Preserve(string game,string stage) {
      foreach(string relative in Mutable) { string oldPath=SafePath(game,relative), newPath=SafePath(stage,relative); if(File.Exists(oldPath)) { Directory.CreateDirectory(Path.GetDirectoryName(newPath)); File.Copy(oldPath,newPath,true); } else if(Directory.Exists(oldPath)) CopyTree(oldPath,newPath); }
    }
    public void CheckAndUpdate() {
      Recover(root); string game=Path.Combine(root,"Game"), backup=Path.Combine(root,"Game.previous");
      if(GameRunning()) throw new IOException("Fermez le jeu avant de vérifier les mises à jour.");
      ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
      using(var handler=new HttpClientHandler { AllowAutoRedirect=false }) using(var http=new HttpClient(handler)) {
        http.Timeout=TimeSpan.FromSeconds(45); http.DefaultRequestHeaders.UserAgent.ParseAdd("TerresPerduesLauncher/1.0");
        var release=Json.Deserialize<Release>(TextGet(http,new Uri("https://api.github.com/repos/"+Repository+"/releases/latest")));
        if(release==null || release.draft || release.prerelease) throw new InvalidDataException("Version GitHub non publiée.");
        var manifestAsset=FindAsset(release,"manifest.json"); var manifest=Json.Deserialize<Manifest>(TextGet(http,new Uri(manifestAsset.browser_download_url)));
        if(manifest==null || ParseVersion(manifest.version)!=ParseVersion(release.tag_name)) throw new InvalidDataException("Version du manifeste incohérente.");
        string current=ReadVersion(game); if(ParseVersion(manifest.version)<=ParseVersion(current) && File.Exists(Path.Combine(game,GameExe))) return;
        bool delta=manifest.patch!=null && manifest.patch.from==current && File.Exists(Path.Combine(game,GameExe));
        Package package=delta?manifest.patch:manifest.full; if(package==null) throw new InvalidDataException("Paquet de mise à jour manquant.");
        Asset asset=FindAsset(release,package.name); string temp=Path.Combine(root,".update-"+Guid.NewGuid().ToString("N")); string stage=Path.Combine(temp,"Game"); Directory.CreateDirectory(temp);
        try {
          string zip=Path.Combine(temp,"download.zip"); report("Nouvelle version : "+manifest.version,0); Download(http,asset,zip,package.sha256);
          report("Préparation des fichiers…",-1); if(delta) CopyTree(game,stage); Extract(zip,stage);
          if(delta && package.delete!=null) foreach(var name in package.delete) { if(IsMutable(name)) continue; string f=SafePath(stage,name); if(File.Exists(f)) File.Delete(f); }
          if(Directory.Exists(game)) Preserve(game,stage);
          if(!File.Exists(Path.Combine(stage,GameExe))) throw new InvalidDataException("Le paquet ne contient pas le client attendu.");
          File.WriteAllText(Path.Combine(stage,"client-version.txt"),manifest.version,new UTF8Encoding(false));
          if(GameRunning()) throw new IOException("Fermez le jeu avant d’appliquer la mise à jour.");
          if(Directory.Exists(backup)) Directory.Delete(backup,true);
          if(Directory.Exists(game)) Directory.Move(game,backup);
          try { Directory.Move(stage,game); } catch { if(!Directory.Exists(game)&&Directory.Exists(backup)) Directory.Move(backup,game); throw; }
          try { if(Directory.Exists(backup)) Directory.Delete(backup,true); } catch { }
          report("Mise à jour installée.",100);
        } finally { try { if(Directory.Exists(temp)) Directory.Delete(temp,true); } catch {} }
      }
    }
  }
}
