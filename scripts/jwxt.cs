#:property PublishAot=false
#:project .bistu-sdk/src/Bistu.Jwxt/ProjektMing.Bistu.Jwxt.csproj

using System.Globalization;
using System.Text;
using System.Text.Json;
using ProjektMing.Bistu;
using ProjektMing.Bistu.Jwxt;
using ProjektMing.Bistu.Jwxt.Models;

const string usage = """
BISTU JWXT
  terms
  campuses TERM
  weeks TERM
  grades [TERM]
  schedule TERM CAMPUS [WEEK]
  exams TERM
  announcements
  rooms CAMPUS DATE FIRST_SECTION LAST_SECTION [MIN_SEATS] [PAGE]
DATE uses YYYY-MM-DD. Credentials come from BISTU_USERNAME and BISTU_PASSWORD.
""";

Console.OutputEncoding = Encoding.UTF8;
if (args is [] or ["--help"])
{
    Console.WriteLine(usage);
    return 0;
}

var username = Environment.GetEnvironmentVariable("BISTU_USERNAME");
var password = Environment.GetEnvironmentVariable("BISTU_PASSWORD");

try
{
    using var bistu = new BistuClient();
    var jwxt = bistu.Jwxt;
    Func<Task<object?>> query = args switch
    {
        ["terms"] => async () => await jwxt.GetTermsAsync(),
        ["campuses", var term] => async () => await jwxt.GetCampusesAsync(term),
        ["weeks", var term] => async () => await jwxt.GetTermWeeksAsync(term),
        ["grades"] => async () => await jwxt.GetGradesAsync(),
        ["grades", var term] => async () => await jwxt.GetGradesAsync(term),
        ["schedule", var term, var campus] => async () => await jwxt.GetScheduleAsync(term, campus),
        ["schedule", var term, var campus, var week] when Positive(week, out var weekNumber)
            => async () => await jwxt.GetScheduleAsync(term, campus, week: weekNumber),
        ["exams", var term] => async () => await jwxt.GetExamsAsync(term),
        ["announcements"] => async () => await GetAnnouncementsAsync(jwxt),
        ["rooms", var campus, var date, var first, var last, .. var options]
            when DateOnly.TryParseExact(date, "yyyy-MM-dd", CultureInfo.InvariantCulture,
                DateTimeStyles.None, out var day)
                && Positive(first, out var firstSection)
                && Positive(last, out var lastSection)
                && firstSection <= lastSection && options.Length <= 2
                && Positive(options.ElementAtOrDefault(0) ?? "1", out var minimumSeats)
                && Positive(options.ElementAtOrDefault(1) ?? "1", out var page)
            => async () => await jwxt.GetEmptyClassroomsAsync(
                new JwxtClassroomQuery(campus, day, firstSection, lastSection,
                    MinimumSeats: minimumSeats, PageNumber: page)),
        _ => throw new ArgumentException()
    };

    if (string.IsNullOrWhiteSpace(username) || string.IsNullOrEmpty(password))
    {
        Console.Error.WriteLine("Missing BISTU_USERNAME or BISTU_PASSWORD.");
        return 2;
    }

    await bistu.LoginWithPasswordAsync(username, password);
    Console.WriteLine(JsonSerializer.Serialize(await query(), new JsonSerializerOptions
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        Converters = { new System.Text.Json.Serialization.JsonStringEnumConverter() }
    }));
    return 0;
}
catch (ArgumentException)
{
    Console.Error.WriteLine(usage);
    return 2;
}
catch (BistuAuthenticationException)
{
    Console.Error.WriteLine("BISTU authentication failed. Check credentials and account status before retrying.");
    return 1;
}
catch (JwxtApiException)
{
    Console.Error.WriteLine("JWXT rejected the query or returned an unexpected response.");
    return 1;
}
catch (JsonException)
{
    Console.Error.WriteLine("JWXT returned an invalid announcement response.");
    return 1;
}
catch (HttpRequestException)
{
    Console.Error.WriteLine("JWXT or BISTU SSO could not be reached, or returned an HTTP error.");
    return 1;
}

static bool Positive(string text, out int number) =>
    int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out number) && number > 0;

static async Task<JsonElement> GetAnnouncementsAsync(IJwxtClient jwxt)
{
    using var response = await jwxt.GetAsync("jwapp/sys/homeapp/api/home/announcement.do?userType=student");
    response.EnsureSuccessStatusCode();
    using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    var root = document.RootElement;
    if (root.ValueKind != JsonValueKind.Object
        || !root.TryGetProperty("code", out var code) || code.ToString() != "0"
        || !root.TryGetProperty("datas", out var data) || data.ValueKind != JsonValueKind.Object
        || !data.TryGetProperty("announcements", out var announcements) || announcements.ValueKind != JsonValueKind.Array)
        throw new JsonException();

    return data.Clone();
}
