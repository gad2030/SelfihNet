using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Text;

namespace SelfishNetv3
{
    internal static class DeviceCsv
    {
        internal sealed class Row
        {
            public IPAddress Ip;
            public PhysicalAddress Mac;
            public string Name;
            public int? DownCapKb;
            public int? UpCapKb;
            public bool? Block;
            public bool? IsGateway;
            public bool? IsLocalPc;
        }

        internal static void Write(string path, IEnumerable<PC> pcs)
        {
            using (var sw = new StreamWriter(path, false, Encoding.UTF8))
            {
                sw.WriteLine("IP,MAC,Name,DownCapKB,UpCapKB,Block,IsGateway,IsLocalPc");
                foreach (var pc in pcs)
                {
                    var downKb = pc.capDown / 1024;
                    var upKb = pc.capUp / 1024;
                    sw.WriteLine(string.Join(",", new string[]
                    {
                        Escape(pc.ip != null ? pc.ip.ToString() : string.Empty),
                        Escape(pc.mac != null ? pc.mac.ToString() : string.Empty),
                        Escape(pc.name ?? string.Empty),
                        Escape(downKb.ToString(CultureInfo.InvariantCulture)),
                        Escape(upKb.ToString(CultureInfo.InvariantCulture)),
                        Escape((pc.redirect ? "true" : "false")),
                        Escape((pc.isGateway ? "true" : "false")),
                        Escape((pc.isLocalPc ? "true" : "false"))
                    }));
                }
            }
        }

        internal static List<Row> Read(string path)
        {
            var rows = new List<Row>();
            using (var sr = new StreamReader(path, Encoding.UTF8, true))
            {
                string headerLine = sr.ReadLine();
                if (headerLine == null)
                    return rows;

                var header = SplitCsvLine(headerLine);
                var map = BuildHeaderMap(header);

                // If header doesn't look like a header, treat it as first data row.
                if (map.Count == 0)
                {
                    AddRowIfValid(rows, SplitCsvLine(headerLine), null);
                }

                string line;
                while ((line = sr.ReadLine()) != null)
                {
                    if (line.Trim().Length == 0)
                        continue;
                    AddRowIfValid(rows, SplitCsvLine(line), map.Count == 0 ? null : map);
                }
            }
            return rows;
        }

        private static void AddRowIfValid(List<Row> rows, List<string> fields, Dictionary<string, int> mapOrNull)
        {
            string ipStr = Get(fields, mapOrNull, "ip", 0);
            string macStr = Get(fields, mapOrNull, "mac", 1);
            string name = Get(fields, mapOrNull, "name", 2);
            string downCapKbStr = Get(fields, mapOrNull, "downcapkb", 3);
            string upCapKbStr = Get(fields, mapOrNull, "upcapkb", 4);
            string blockStr = Get(fields, mapOrNull, "block", 5);
            string isGatewayStr = Get(fields, mapOrNull, "isgateway", 6);
            string isLocalPcStr = Get(fields, mapOrNull, "islocalpc", 7);

            IPAddress ip;
            if (!IPAddress.TryParse((ipStr ?? string.Empty).Trim(), out ip))
                return;

            PhysicalAddress mac = null;
            macStr = (macStr ?? string.Empty).Trim();
            if (macStr.Length > 0)
            {
                var normalized = macStr.Replace("-", string.Empty).Replace(":", string.Empty).Replace(".", string.Empty);
                try { mac = PhysicalAddress.Parse(normalized); }
                catch { mac = null; }
            }

            int temp;
            int? downKb = int.TryParse((downCapKbStr ?? string.Empty).Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out temp) ? (int?)temp : null;
            int? upKb = int.TryParse((upCapKbStr ?? string.Empty).Trim(), NumberStyles.Integer, CultureInfo.InvariantCulture, out temp) ? (int?)temp : null;

            bool btemp;
            bool? block = bool.TryParse((blockStr ?? string.Empty).Trim(), out btemp) ? (bool?)btemp : null;
            bool? isGateway = bool.TryParse((isGatewayStr ?? string.Empty).Trim(), out btemp) ? (bool?)btemp : null;
            bool? isLocalPc = bool.TryParse((isLocalPcStr ?? string.Empty).Trim(), out btemp) ? (bool?)btemp : null;

            rows.Add(new Row
            {
                Ip = ip,
                Mac = mac,
                Name = name ?? string.Empty,
                DownCapKb = downKb,
                UpCapKb = upKb,
                Block = block,
                IsGateway = isGateway,
                IsLocalPc = isLocalPc
            });
        }

        private static Dictionary<string, int> BuildHeaderMap(List<string> header)
        {
            var map = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < header.Count; i++)
            {
                var key = (header[i] ?? string.Empty).Trim();
                if (key.Length == 0)
                    continue;
                map[key.Replace(" ", string.Empty)] = i;
            }

            // A weak heuristic: if there isn't an IP-ish column, it's probably not a header.
            if (!map.ContainsKey("ip") && !map.ContainsKey("ipaddress"))
                return new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);

            // Normalize common variants
            if (!map.ContainsKey("ip") && map.ContainsKey("ipaddress")) map["ip"] = map["ipaddress"];
            if (!map.ContainsKey("mac") && map.ContainsKey("macaddress")) map["mac"] = map["macaddress"];
            if (!map.ContainsKey("downcapkb") && map.ContainsKey("downcap")) map["downcapkb"] = map["downcap"];
            if (!map.ContainsKey("upcapkb") && map.ContainsKey("uploadcap")) map["upcapkb"] = map["uploadcap"];

            return map;
        }

        private static string Get(List<string> fields, Dictionary<string, int> mapOrNull, string key, int fallbackIndex)
        {
            if (mapOrNull != null && mapOrNull.Count > 0)
            {
                int idx;
                if (mapOrNull.TryGetValue(key, out idx))
                    return idx >= 0 && idx < fields.Count ? fields[idx] : string.Empty;
            }
            return fallbackIndex >= 0 && fallbackIndex < fields.Count ? fields[fallbackIndex] : string.Empty;
        }

        private static string Escape(string value)
        {
            if (value == null)
                return string.Empty;
            bool mustQuote = value.IndexOf(',') >= 0 || value.IndexOf('"') >= 0 || value.IndexOf('\n') >= 0 || value.IndexOf('\r') >= 0;
            if (!mustQuote)
                return value;
            return "\"" + value.Replace("\"", "\"\"") + "\"";
        }

        private static List<string> SplitCsvLine(string line)
        {
            var result = new List<string>();
            if (line == null)
                return result;

            var sb = new StringBuilder();
            bool inQuotes = false;
            for (int i = 0; i < line.Length; i++)
            {
                char c = line[i];
                if (inQuotes)
                {
                    if (c == '"')
                    {
                        if (i + 1 < line.Length && line[i + 1] == '"')
                        {
                            sb.Append('"');
                            i++;
                        }
                        else
                        {
                            inQuotes = false;
                        }
                    }
                    else
                    {
                        sb.Append(c);
                    }
                }
                else
                {
                    if (c == ',')
                    {
                        result.Add(sb.ToString());
                        sb.Length = 0;
                    }
                    else if (c == '"')
                    {
                        inQuotes = true;
                    }
                    else
                    {
                        sb.Append(c);
                    }
                }
            }
            result.Add(sb.ToString());
            return result;
        }
    }
}

