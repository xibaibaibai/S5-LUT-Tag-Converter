using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal sealed class LutConverterForm : Form
{
    private static readonly Encoding Utf8 = new UTF8Encoding(false);
    private static readonly string[] PhotoStyles = {
        "自动读取源文件标签", "不加标签", "V-Log (VLOG)", "标准 (STD)",
        "自然 (NAT)", "生动 (VIVD)", "L.ClassicNeo (LCLASN)", "平坦 (FLAT)",
        "风景 (LAND)", "人像 (PORT)", "单色 (MONO)", "L.单色 (LMONO)",
        "L.单色 D (LMONOD)", "L.单色 S (LMONOS)", "Cinelike D2 (CNED2)",
        "Cinelike V2 (CNEV2)", "Like709 (709L)", "Like2100(HLG) (2100HLG)"
    };
    private const int SourceColumn = 0;
    private const int OutputNameColumn = 1;
    private const int DisplayTitleColumn = 2;
    private const int MaxTitleBytes = 23;
    private readonly DataGridView files = new DataGridView {
        Dock = DockStyle.Fill, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill,
        SelectionMode = DataGridViewSelectionMode.FullRowSelect, EditMode = DataGridViewEditMode.EditOnEnter,
        AllowUserToAddRows = false, AllowUserToDeleteRows = false, AllowUserToResizeRows = false,
        RowHeadersVisible = false, BackgroundColor = SystemColors.Window, BorderStyle = BorderStyle.FixedSingle
    };
    private readonly FlowLayoutPanel fileActions;
    private readonly ComboBox styles = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 195 };
    private readonly ComboBox grids = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 68 };
    private readonly TextBox output = new TextBox { Dock = DockStyle.Fill };
    private readonly CheckBox clip = new CheckBox { Text = "兼容超范围颜色（插值后裁剪至 0–1）", Checked = true, AutoSize = true };
    private readonly Label status = LabelOf("请选择 .cube 文件。");
    private readonly Label count = LabelOf("0 个文件");
    private readonly Button start = ButtonOf("开始转换");
    private readonly Button showResult = ButtonOf("打开结果目录");
    private string lastOutput;
    private bool busy;

    [STAThread]
    private static void Main()
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new LutConverterForm());
    }

    private LutConverterForm()
    {
        Text = "S5 LUT 格调转换器 v2";
        ClientSize = new Size(830, 510);
        MinimumSize = new Size(690, 490);
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.Dpi;
        Font = new Font("Microsoft YaHei UI", 9f);
        BackColor = SystemColors.Window;

        styles.Items.AddRange(PhotoStyles);
        styles.SelectedIndex = 0;
        grids.Items.AddRange(new object[] { "17³", "33³" });
        grids.SelectedIndex = 0;
        output.Text = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "Tagged_S5L");
        files.Columns.Add(new DataGridViewTextBoxColumn {
            HeaderText = "原 CUBE 文件", ReadOnly = true, FillWeight = 54,
            MinimumWidth = 180, SortMode = DataGridViewColumnSortMode.NotSortable
        });
        files.Columns.Add(new DataGridViewTextBoxColumn {
            HeaderText = "输出文件名（可编辑）", FillWeight = 20,
            MinimumWidth = 165, SortMode = DataGridViewColumnSortMode.NotSortable
        });
        files.Columns.Add(new DataGridViewTextBoxColumn {
            HeaderText = "机内显示名（可编辑）", FillWeight = 26,
            MinimumWidth = 170, SortMode = DataGridViewColumnSortMode.NotSortable
        });
        files.CellParsing += (sender, args) => {
            string value = Convert.ToString(args.Value).Trim();
            if (args.ColumnIndex == OutputNameColumn) {
                if (value.Length != 0 && !value.Contains(".")) value += ".S5L";
                else if (value.EndsWith(".S5L", StringComparison.OrdinalIgnoreCase))
                    value = value.Substring(0, value.Length - 4) + ".S5L";
            } else if (args.ColumnIndex == DisplayTitleColumn) {
                value = value.Length == 0 ? (string)files.Rows[args.RowIndex].Tag : FitDisplayTitle(value);
            } else {
                return;
            }
            args.Value = value;
            args.ParsingApplied = true;
        };
        showResult.Enabled = false;
        start.Click += StartConversion;
        showResult.Click += (sender, args) => {
            try { Process.Start(new ProcessStartInfo(lastOutput) { UseShellExecute = true }); }
            catch (Exception error) { ShowError(error.Message); }
        };

        var add = ButtonOf("添加 CUBE 文件");
        add.Click += async (sender, args) => await AddFilesAsync();
        var remove = ButtonOf("移除选中");
        remove.Click += (sender, args) => {
            files.EndEdit();
            foreach (var index in files.SelectedRows.Cast<DataGridViewRow>().Select(row => row.Index)
                .OrderByDescending(value => value).ToArray())
                files.Rows.RemoveAt(index);
            UpdateCount();
        };
        var clear = ButtonOf("清空列表");
        clear.Click += (sender, args) => { files.Rows.Clear(); UpdateCount(); };
        fileActions = Row(add, remove, clear, count);
        var browse = ButtonOf("浏览…");
        browse.Click += (sender, args) => {
            using (var picker = new FolderBrowserDialog { Description = "选择输出目录", SelectedPath = output.Text })
                if (picker.ShowDialog(this) == DialogResult.OK) output.Text = picker.SelectedPath;
        };

        var title = LabelOf("LUT 格调转换器");
        title.Font = new Font(Font.FontFamily, 17f, FontStyle.Bold);
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 11, Padding = new Padding(22, 16, 22, 16) };
        for (int row = 0; row < layout.RowCount; row++)
            layout.RowStyles.Add(row == 3 ? new RowStyle(SizeType.Percent, 100) : new RowStyle(SizeType.AutoSize));
        layout.Controls.Add(title, 0, 0);
        layout.Controls.Add(LabelOf("将 .cube 转为 Luminol .S5L，并写入所选基础格调。"), 0, 1);
        layout.Controls.Add(fileActions, 0, 2);
        layout.Controls.Add(files, 0, 3);
        layout.Controls.Add(LabelOf(
            "输出文件名：主名为 1–8 个英文字母、数字、下划线或连字符。\n" +
            "机内显示名：默认用 TITLE 或原文件主名，清空恢复默认。最多 23 个纯英文字符。"), 0, 4);
        layout.Controls.Add(Row(LabelOf("基础格调"), styles, LabelOf("        输出精度"), grids), 0, 5);
        layout.Controls.Add(clip, 0, 6);
        layout.Controls.Add(LabelOf("输出目录"), 0, 7);
        var pathRow = new TableLayoutPanel { ColumnCount = 2, RowCount = 1, Dock = DockStyle.Top, AutoSize = true };
        pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        pathRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));
        pathRow.Controls.Add(output, 0, 0);
        pathRow.Controls.Add(browse, 1, 0);
        layout.Controls.Add(pathRow, 0, 8);
        layout.Controls.Add(Row(start, showResult), 0, 9);
        status.AutoEllipsis = true;
        status.AutoSize = false;
        status.Dock = DockStyle.Fill;
        status.Height = 26;
        layout.Controls.Add(status, 0, 10);
        Controls.Add(layout);
        AcceptButton = start;
        FormClosing += (sender, args) => {
            if (busy) {
                args.Cancel = true;
                MessageBox.Show(this, "请等当前批次完成。", Text);
            }
        };
    }

    private static Label LabelOf(string text)
    {
        return new Label { Text = text, AutoSize = true, Margin = new Padding(2, 5, 6, 5) };
    }

    private static Button ButtonOf(string text)
    {
        return new Button { Text = text, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, MinimumSize = new Size(76, 28) };
    }

    private static FlowLayoutPanel Row(params Control[] controls)
    {
        var row = new FlowLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Dock = DockStyle.Top, WrapContents = false, Margin = new Padding(0, 5, 0, 4) };
        row.Controls.AddRange(controls);
        return row;
    }

    private async Task AddFilesAsync()
    {
        string[] paths;
        using (var picker = new OpenFileDialog { Title = "选择 CUBE LUT", Filter = "CUBE LUT (*.cube)|*.cube", Multiselect = true }) {
            if (picker.ShowDialog(this) != DialogResult.OK) return;
            paths = picker.FileNames;
        }
        await AppendFilesAsync(paths);
    }

    private async Task AppendFilesAsync(IEnumerable<string> paths)
    {
        if (busy || !files.EndEdit()) return;
        var rows = files.Rows.Cast<DataGridViewRow>();
        var seen = new HashSet<string>(rows.Select(row => Convert.ToString(row.Cells[SourceColumn].Value)),
            StringComparer.OrdinalIgnoreCase);
        var newPaths = paths.Where(seen.Add).ToArray();
        if (newPaths.Length == 0) return;

        SetBusy(true);
        status.Text = "正在读取 CUBE 标题…";
        try {
            var result = await Task.Run(() => RunWorker(new { action = "read_titles", sources = newPaths }));
            var titles = ((System.Collections.IEnumerable)result["titles"]).Cast<string>().ToArray();
            if (titles.Length != newPaths.Length) throw new InvalidOperationException("返回的标题数量与文件数量不一致。");

            var names = new HashSet<string>(rows.Select(row => Convert.ToString(row.Cells[OutputNameColumn].Value)),
                StringComparer.OrdinalIgnoreCase);
            int ordinal = files.Rows.Count + 1;
            for (int index = 0; index < newPaths.Length; index++) {
                string path = newPaths[index];
                string stem = Path.GetFileNameWithoutExtension(path);
                string prefix = Regex.Replace(stem.ToUpperInvariant(), "[^A-Z0-9_-]", "");
                prefix = prefix.Length == 0 ? "LUT" : prefix.Substring(0, Math.Min(prefix.Length, 4));
                string name;
                do {
                    name = prefix + ordinal.ToString("D4", System.Globalization.CultureInfo.InvariantCulture) + ".S5L";
                    ordinal++;
                } while (!names.Add(name));
                string title = titles[index] ?? FitDisplayTitle(stem);
                int row = files.Rows.Add(path, name, title);
                files.Rows[row].Tag = title;
            }
            UpdateCount();
            status.Text = titles.Any(value => value == null) ? "部分标题读取失败，已暂用原文件名。" : "";
        }
        catch (Exception error) { status.Text = "读取 CUBE 标题失败。"; ShowError(error.Message); }
        finally { SetBusy(false); }
    }

    private static string FitDisplayTitle(string title)
    {
        byte[] bytes = Utf8.GetBytes(title);
        if (bytes.Length <= MaxTitleBytes) return title;
        int length = MaxTitleBytes;
        while ((bytes[length] & 0xc0) == 0x80) length--;
        return Utf8.GetString(bytes, 0, length);
    }

    private void SetBusy(bool value)
    {
        busy = value;
        start.Enabled = !value;
        files.Enabled = !value;
        fileActions.Enabled = !value;
    }

    private void UpdateCount()
    {
        count.Text = files.Rows.Count + " 个文件";
    }

    private async void StartConversion(object sender, EventArgs args)
    {
        if (busy) return;
        if (!files.EndEdit()) return;
        if (files.Rows.Count == 0 || string.IsNullOrWhiteSpace(output.Text)) {
            MessageBox.Show(this, "请选择 CUBE 文件和输出目录。", Text);
            return;
        }

        SetBusy(true);
        status.Text = "正在准备转换…";
        var request = new {
            entries = files.Rows.Cast<DataGridViewRow>().Select(row => new {
                source = Convert.ToString(row.Cells[SourceColumn].Value),
                output_name = Convert.ToString(row.Cells[OutputNameColumn].Value),
                display_title = Convert.ToString(row.Cells[DisplayTitleColumn].Value)
            }).ToArray(),
            output = output.Text.Trim(),
            grid = grids.SelectedIndex == 0 ? 17 : 33,
            style = styles.SelectedIndex == 0 ? (int?)null : styles.SelectedIndex - 1,
            clip = clip.Checked
        };
        var progress = new Progress<string>(message => status.Text = message);
        try {
            var result = await Task.Run(() => RunWorker(request, progress));
            lastOutput = (string)result["folder"];
            int unlabeled = (int)result["unlabeled"];
            showResult.Enabled = true;
            status.Text = "转换完成  " + Path.GetFileName(lastOutput) +
                (unlabeled == 0 ? "" : "。未标注：" + unlabeled);
        }
        catch (Exception error) { status.Text = "转换失败。"; ShowError(error.Message); }
        finally { SetBusy(false); }
    }

    private void ShowError(string message)
    {
        MessageBox.Show(this, message, Text, MessageBoxButtons.OK, MessageBoxIcon.Error);
    }

    private static Dictionary<string, object> RunWorker(object request, IProgress<string> progress = null)
    {
        string work = Path.Combine(Path.GetTempPath(), "s5-lut-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(work);
        string worker = Path.Combine(work, "lut_worker.exe");
        try {
            using (var source = Assembly.GetExecutingAssembly().GetManifestResourceStream("S5.LutWorker"))
            using (var destination = new FileStream(worker, FileMode.CreateNew))
                source.CopyTo(destination);

            var options = new ProcessStartInfo(worker) {
                WorkingDirectory = work, CreateNoWindow = true, UseShellExecute = false,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Utf8, StandardErrorEncoding = Utf8
            };
            var serializer = new JavaScriptSerializer();
            using (var process = Process.Start(options)) {
                var stderr = process.StandardError.ReadToEndAsync();
                using (var input = new StreamWriter(process.StandardInput.BaseStream, Utf8))
                    input.Write(serializer.Serialize(request));
                string line;
                string error = null;
                Dictionary<string, object> result = null;
                while ((line = process.StandardOutput.ReadLine()) != null) {
                    var data = serializer.Deserialize<Dictionary<string, object>>(line);
                    string kind = (string)data["kind"];
                    if (kind == "status" && progress != null) progress.Report((string)data["message"]);
                    if (kind == "error") error = (string)data["message"];
                    if (kind == "done") result = data;
                }
                process.WaitForExit();
                if (error != null) throw new InvalidOperationException(error);
                if (process.ExitCode != 0 || result == null) {
                    string diagnostic = stderr.GetAwaiter().GetResult().Trim();
                    throw new InvalidOperationException("转换引擎未完成。" + (diagnostic.Length == 0 ? "" : "\n" + diagnostic));
                }
                return result;
            }
        }
        finally {
            CleanWorkerFiles(work, worker);
        }
    }

    private static void CleanWorkerFiles(string work, string worker)
    {
        // Windows can still hold a handle after the worker exits. Cleanup must
        // preserve the completed result or the original conversion error.
        for (int attempt = 0; attempt < 4; attempt++) {
            if (attempt != 0) System.Threading.Thread.Sleep(50 * attempt);
            try {
                File.Delete(worker);
                Directory.Delete(work);
                return;
            }
            catch (DirectoryNotFoundException) { return; }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }
}
