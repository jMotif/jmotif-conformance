package net.seninp.jmotif;

import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import net.seninp.jmotif.sax.NumerosityReductionStrategy;
import net.seninp.jmotif.sax.SAXException;
import net.seninp.jmotif.text.Params;
import net.seninp.jmotif.text.TextProcessor;
import net.seninp.jmotif.text.WordBag;
import net.seninp.util.UCRUtils;

/**
 * Conformance driver for sax-vsm classification and cosine similarity checks.
 */
public class SaxVSMConformanceRunner {

  public static void main(String[] args) throws Exception {
    String operation = "saxvsm_classify";
    String repoRoot = ".";
    String trainPath = null;
    String testPath = null;
    int window = 30;
    int paa = 4;
    int alphabet = 3;
    double threshold = 0.01;
    String nrStrategy = "EXACT";
    List<String> bagSpecs = new ArrayList<>();
    String testBagSpec = null;

    for (int i = 0; i < args.length; i++) {
      switch (args[i]) {
        case "--operation":
          operation = args[++i];
          break;
        case "--repo-root":
          repoRoot = args[++i];
          break;
        case "--train":
          trainPath = args[++i];
          break;
        case "--test":
          testPath = args[++i];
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
        case "--threshold":
          threshold = Double.parseDouble(args[++i]);
          break;
        case "--nr-strategy":
          nrStrategy = args[++i];
          break;
        case "--bag":
          bagSpecs.add(args[++i]);
          break;
        case "--test-bag":
          testBagSpec = args[++i];
          break;
        default:
          throw new IllegalArgumentException("unknown flag: " + args[i]);
      }
    }

    if ("saxvsm_cosine".equals(operation)) {
      if (bagSpecs.isEmpty() || testBagSpec == null) {
        usage();
      }
      runCosine(bagSpecs, testBagSpec);
      return;
    }

    if (!"saxvsm_classify".equals(operation)) {
      throw new IllegalArgumentException("unsupported operation: " + operation);
    }

    if (trainPath == null || testPath == null) {
      usage();
    }

    Map<String, List<double[]>> train = UCRUtils
        .readUCRData(Paths.get(repoRoot, trainPath).toString());
    Map<String, List<double[]>> test = UCRUtils
        .readUCRData(Paths.get(repoRoot, testPath).toString());
    Params params = new Params(window, paa, alphabet, threshold,
        NumerosityReductionStrategy.valueOf(nrStrategy.toUpperCase()));
    SAXVSMEvaluator.Result result = SAXVSMEvaluator.evaluate(train, test, params);
    System.out.printf(
        "{\"accuracy\":%s,\"error\":%s,\"correct\":%d,\"total\":%d}%n",
        trimDouble(result.getAccuracy()),
        trimDouble(result.getError()),
        result.getCorrect(),
        result.getTotal());
  }

  private static void runCosine(List<String> bagSpecs, String testBagSpec) {
    List<WordBag> bags = new ArrayList<>();
    for (String spec : bagSpecs) {
      int colon = spec.indexOf(':');
      bags.add(parseWordBag(spec.substring(0, colon), spec.substring(colon + 1)));
    }
    TextProcessor tp = new TextProcessor();
    HashMap<String, HashMap<String, Double>> tfidf = tp.computeTFIDF(bags);
    List<String> classes = new ArrayList<>(tfidf.keySet());
    Collections.sort(classes);
    WordBag testBag = parseWordBag("test", testBagSpec);
    StringBuilder sb = new StringBuilder("{\"cosines\":{");
    for (int i = 0; i < classes.size(); i++) {
      if (i > 0) {
        sb.append(',');
      }
      String cls = classes.get(i);
      double cos = tp.cosineSimilarity(testBag, tfidf.get(cls));
      String escaped = cls.replace("\\", "\\\\").replace("\"", "\\\"");
      sb.append('"').append(escaped).append("\":").append(trimDouble(cos));
    }
    sb.append("}}");
    System.out.println(sb);
  }

  private static WordBag parseWordBag(String label, String spec) {
    WordBag bag = new WordBag(label);
    for (String entry : spec.split(",")) {
      int eq = entry.lastIndexOf('=');
      bag.addWord(entry.substring(0, eq), Integer.parseInt(entry.substring(eq + 1)));
    }
    return bag;
  }

  private static String trimDouble(double value) {
    String text = Double.toString(value);
    if (text.contains("E") || text.contains("e")) {
      return String.format("%.15g", value);
    }
    return text;
  }

  private static void usage() {
    System.err.println("usage: SaxVSMConformanceRunner [--operation saxvsm_classify] "
        + "--train PATH --test PATH [--repo-root PATH] [--window N] [--paa N] [--alphabet N] "
        + "[--threshold X] [--nr-strategy NAME]");
    System.err.println("   or: SaxVSMConformanceRunner --operation saxvsm_cosine "
        + "--bag LABEL:W=N[,...] [--bag ...] --test-bag W=N[,...]");
    System.exit(2);
  }
}
