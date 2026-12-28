import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Random;
import net.seninp.gi.logic.GrammarRules;
import net.seninp.gi.logic.RuleInterval;
import net.seninp.gi.repair.RePairFactory;
import net.seninp.gi.repair.RePairGrammar;
import net.seninp.gi.sequitur.SequiturFactory;
import net.seninp.grammarviz.anomaly.RRAImplementation;
import net.seninp.grammarviz.anomaly.RRAIntervalBuilder;
import net.seninp.jmotif.sax.NumerosityReductionStrategy;
import net.seninp.jmotif.sax.SAXException;
import net.seninp.jmotif.sax.SAXProcessor;
import net.seninp.jmotif.sax.TSProcessor;
import net.seninp.jmotif.sax.alphabet.NormalAlphabet;
import net.seninp.jmotif.sax.datastructure.SAXRecords;
import net.seninp.jmotif.sax.discord.DiscordRecord;
import net.seninp.jmotif.sax.discord.DiscordRecords;
import net.seninp.jmotif.sax.discord.HOTSAXImplementation;
import net.seninp.util.NaNImputation;

/**
 * Conformance driver for RRA (Rare Rule Anomaly) discord discovery.
 *
 * <p>Builds the candidate intervals as GrammarViz's RePair RRA path does: RePair on the composed
 * SAX string, rule intervals from {@code RePairGrammar.buildIntervals}, then
 * {@link RRAIntervalBuilder#buildFromGrammarRules} (with the SAX window, as the GrammarViz CLI
 * calls it), which adds every uncovered run of at least {@code max(2, paa)} points, or of at least
 * {@code max(2, paa, window)} points when the run touches either end of the series. Then
 * {@link RRAImplementation}. Like the GrammarViz CLI, it first imputes NaN with GrammarViz's
 * {@link NaNImputation}. Unlike the CLI, SAX runs single-threaded ({@code SAXProcessor}) and the
 * phase-2 shuffle is seeded. Needs a GrammarViz after 3.1.0 (GrammarViz2/grammarviz2_src#107).
 */
public class RRAConformanceRunner {

  public static void main(String[] args) throws Exception {
    String repoRoot = ".";
    String seriesPath = null;
    int sliceStart = 0;
    Integer sliceEnd = null;
    int window = 100;
    int paa = 4;
    int alphabet = 4;
    int numDiscords = 1;
    double threshold = 0.01;
    String nrStrategy = "NONE";
    int seed = 0;
    String grammar = "repair";

    for (int i = 0; i < args.length; i++) {
      switch (args[i]) {
        case "--repo-root":
          repoRoot = args[++i];
          break;
        case "--series":
          seriesPath = args[++i];
          break;
        case "--slice-start":
          sliceStart = Integer.parseInt(args[++i]);
          break;
        case "--slice-end":
          sliceEnd = Integer.parseInt(args[++i]);
          break;
        case "--window":
          window = Integer.parseInt(args[++i]);
          break;
        case "--paa":
          paa = Integer.parseInt(args[++i]);
          break;
        case "--alphabet":
          alphabet = Integer.parseInt(args[++i]);
          break;
        case "--num-discords":
          numDiscords = Integer.parseInt(args[++i]);
          break;
        case "--threshold":
          threshold = Double.parseDouble(args[++i]);
          break;
        case "--nr-strategy":
          nrStrategy = args[++i];
          break;
        case "--seed":
          seed = Integer.parseInt(args[++i]);
          break;
        case "--grammar":
          grammar = args[++i];
          break;
        default:
          throw new IllegalArgumentException("unknown flag: " + args[i]);
      }
    }
    if (seriesPath == null) {
      throw new IllegalArgumentException("--series is required");
    }

    double[] series = NaNImputation
        .interpolateNaN(loadSeries(Paths.get(repoRoot, seriesPath), sliceStart, sliceEnd));
    printResult(
        runRra(series, window, paa, alphabet, nrStrategy, threshold, numDiscords, seed, grammar));
  }

  static RraResult runRra(double[] series, int window, int paa, int alphabet, String nrStrategy,
      double threshold, int numDiscords, int seed, String grammarName) throws Exception {
    SAXRecords saxRecords = saxViaWindow(series, window, paa, alphabet, threshold, nrStrategy);
    saxRecords.buildIndex();

    GrammarRules rules;
    if ("sequitur".equals(grammarName)) {
      rules = SequiturFactory.runSequitur(saxRecords.getSAXString(" ")).toGrammarRulesData();
      SequiturFactory.updateRuleIntervals(rules, saxRecords, true, series, window, paa);
    }
    else if ("repair".equals(grammarName)) {
      RePairGrammar grammar = RePairFactory.buildGrammar(saxRecords);
      grammar.expandRules();
      grammar.buildIntervals(saxRecords, series, window);
      rules = grammar.toGrammarRulesData();
    }
    else {
      throw new IllegalArgumentException("unsupported grammar: " + grammarName);
    }
    ArrayList<RuleInterval> intervals = RRAIntervalBuilder
        .buildFromGrammarRules(rules, series.length, window, paa)
        .getIntervals();

    DiscordRecords discords = RRAImplementation.series2RRAAnomalies(series, numDiscords, intervals,
        threshold, new Random(seed));
    // No discord is a valid answer (a repeated pattern); the checks that need top_discord or
    // hotsax_top_position fail when they are missing.
    ArrayList<int[]> spans = new ArrayList<int[]>();
    for (int i = 0; i < discords.getSize(); i++) {
      DiscordRecord d = discords.get(i);
      spans.add(new int[] { d.getPosition(), d.getPosition() + d.getLength() });
    }

    DiscordRecords hot = HOTSAXImplementation.series2Discords(series, 1, window, paa, alphabet,
        parseNrStrategy(nrStrategy), threshold);
    Integer hotPos = hot.getSize() > 0 ? hot.get(0).getPosition() : null;

    return new RraResult(spans, hotPos);
  }

  private static SAXRecords saxViaWindow(double[] series, int window, int paa, int alphabet,
      double threshold, String nrStrategy) throws SAXException {
    SAXProcessor sp = new SAXProcessor();
    NormalAlphabet na = new NormalAlphabet();
    SAXRecords res = sp.ts2saxViaWindow(series, window, paa, na.getCuts(alphabet),
        parseNrStrategy(nrStrategy), threshold);
    res.buildIndex();
    return res;
  }

  private static NumerosityReductionStrategy parseNrStrategy(String value) {
    return NumerosityReductionStrategy.valueOf(value.toUpperCase());
  }

  private static double[] loadSeries(Path path, int start, Integer end)
      throws IOException, SAXException {
    double[] full = TSProcessor.readFileColumn(path.toString(), 0, 0);
    int last = end == null ? full.length : Math.min(end, full.length);
    int length = Math.max(0, last - start);
    double[] slice = new double[length];
    System.arraycopy(full, start, slice, 0, length);
    return slice;
  }

  private static void appendSpan(StringBuilder sb, int[] span) {
    sb.append("{\"start\":").append(span[0]).append(",\"end\":").append(span[1]).append('}');
  }

  private static void printResult(RraResult result) {
    StringBuilder sb = new StringBuilder("{\"rra_discords\":[");
    for (int i = 0; i < result.spans.size(); i++) {
      if (i > 0) {
        sb.append(',');
      }
      appendSpan(sb, result.spans.get(i));
    }
    sb.append(']');
    if (!result.spans.isEmpty()) {
      sb.append(",\"top_discord\":");
      appendSpan(sb, result.spans.get(0));
    }
    if (result.hotPos != null) {
      sb.append(",\"hotsax_top_position\":").append(result.hotPos);
    }
    sb.append('}');
    System.out.println(sb);
  }

  static final class RraResult {
    final ArrayList<int[]> spans;
    final Integer hotPos;

    RraResult(ArrayList<int[]> spans, Integer hotPos) {
      this.spans = spans;
      this.hotPos = hotPos;
    }
  }
}
