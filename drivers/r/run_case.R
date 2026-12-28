#!/usr/bin/env Rscript

suppressPackageStartupMessages({
  library(jsonlite)
  library(jmotif)
})

args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 1) {
  stop("usage: run_case.R <case.json>", call. = FALSE)
}

repo_root <- Sys.getenv("JMOTIF_CONFORMANCE_ROOT", unset = normalizePath("."))

# The case file may be given relative to the current directory or to cases/.
# fromJSON() parses a string that is not a file as JSON text, so check first.
resolve_case_path <- function(name, root) {
  for (candidate in c(name, file.path(root, "cases", name))) {
    if (file.exists(candidate) && !dir.exists(candidate)) {
      return(normalizePath(candidate))
    }
  }
  stop(sprintf("case file not found: %s (looked in %s and %s)",
               name, getwd(), file.path(root, "cases")), call. = FALSE)
}

case <- fromJSON(resolve_case_path(args[1], repo_root), simplifyVector = FALSE)

load_series <- function(case, root) {
  path <- file.path(root, case$series)
  values <- scan(path, quiet = TRUE)
  slice <- case$slice
  start <- if (is.null(slice[[1]])) 1L else as.integer(slice[[1]]) + 1L
  end <- if (is.null(slice[[2]])) length(values) else as.integer(slice[[2]])
  values[start:end]
}

nr_strategy_r <- function(value) tolower(value)

load_sax_string <- function(case, root) {
  if (!is.null(case[["sax_string"]])) {
    return(trimws(case[["sax_string"]]))
  }
  if (is.null(case[["sax_string_file"]])) {
    stop("case requires sax_string or sax_string_file", call. = FALSE)
  }
  path <- file.path(root, case[["sax_string_file"]])
  text <- paste(readLines(path, warn = FALSE), collapse = " ")
  return(trimws(gsub("\\s+", " ", text)))
}

repair_rules_from_grammar <- function(grammar) {
  rules <- lapply(seq_along(grammar), function(i) {
    rec <- grammar[[i]]
    rid <- as.integer(sub("^R", "", as.character(rec$rule_name)[1]))
    list(
      rule_id = rid,
      rule_string = as.character(rec$rule_string)[1],
      expanded_rule_string = as.character(rec$expanded_rule_string)[1]
    )
  })
  r0 <- Filter(function(r) r$rule_id == 0L, rules)[[1]]
  r0_rule <- r0$rule_string
  r0_expanded <- r0$expanded_rule_string
  list(
    input = r0_expanded,
    r0_rule_string = trimws(r0_rule),
    decompressed = trimws(r0_expanded),
    r0_no_repeated_digram = r0_no_repeated_digram(r0_rule),
    rules = rules
  )
}

r0_no_repeated_digram <- function(r0_rule_string) {
  text <- trimws(as.character(r0_rule_string)[1])
  if (!nzchar(text)) {
    return(TRUE)
  }
  tokens <- strsplit(text, "\\s+")[[1]]
  if (length(tokens) < 2) {
    return(TRUE)
  }
  digrams <- paste(tokens[-length(tokens)], tokens[-1], sep = " ")
  !any(duplicated(digrams))
}

load_ucr_data <- function(path) {
  data <- list()
  lines <- readLines(path, warn = FALSE)
  for (line in lines) {
    line <- trimws(line)
    if (!nzchar(line)) {
      next
    }
    parts <- strsplit(gsub(",", " ", line), "\\s+")[[1]]
    parts <- parts[nzchar(parts)]
    if (length(parts) < 2) {
      next
    }
    label <- parts[[1]]
    label_num <- suppressWarnings(as.numeric(label))
    if (!is.na(label_num)) {
      label <- as.character(as.integer(round(label_num)))
    }
    values <- as.numeric(parts[-1])
    if (is.null(data[[label]])) {
      data[[label]] <- list(values)
    } else {
      data[[label]] <- c(data[[label]], list(values))
    }
  }
  data
}

saxvsm_predict_label <- function(bag, tfidf) {
  cosines <- cosine_sim(list(bag = bag, tfidf = tfidf))
  vals <- cosines$cosines
  if (length(unique(vals)) <= 1) {
    return(NA_character_)
  }
  cosines$classes[[which.max(vals)]]
}

run_saxvsm_classify <- function(case, root) {
  params <- case$params
  train <- load_ucr_data(file.path(root, case$train))
  test <- load_ucr_data(file.path(root, case$test))
  nr <- nr_strategy_r(params$nr_strategy)
  class_name <- function(label) paste0("c", label)
  bags <- setNames(
    lapply(names(train), function(label) {
      mat <- do.call(rbind, train[[label]])
      manyseries_to_wordbag(
        mat,
        params$window,
        params$paa,
        params$alphabet,
        nr,
        params$threshold
      )
    }),
    vapply(names(train), class_name, character(1))
  )
  tfidf <- bags_to_tfidf(bags)
  correct <- 0L
  total <- 0L
  for (label in names(test)) {
    for (series in test[[label]]) {
      total <- total + 1L
      bag <- series_to_wordbag(
        series,
        params$window,
        params$paa,
        params$alphabet,
        nr,
        params$threshold
      )
      predicted <- saxvsm_predict_label(bag, tfidf)
      if (!is.na(predicted)) {
        predicted <- sub("^c", "", predicted)
      }
      if (!is.na(predicted) && identical(predicted, label)) {
        correct <- correct + 1L
      }
    }
  }
  accuracy <- if (total == 0L) 0 else correct / total
  list(
    accuracy = accuracy,
    error = 1 - accuracy,
    correct = correct,
    total = total
  )
}

# The 64-bit IEEE pattern of each double as 16 hex digits, sign and NaN payload kept.
double_bits <- function(x) {
  vapply(x, function(v) {
    paste(as.character(writeBin(v, raw(), size = 8L, endian = "big")), collapse = "")
  }, character(1), USE.NAMES = FALSE)
}

run_interpolate_nan <- function(case) {
  values <- as.numeric(unlist(case$values))
  imputed <- interpolate_nan(values)
  list(input_bits = I(double_bits(values)), values_bits = I(double_bits(imputed)))
}

wordbag_from_list <- function(bag) {
  data.frame(words = names(bag), counts = as.integer(unlist(bag)), stringsAsFactors = FALSE)
}

run_case <- function(case, root) {
  op <- case$operation
  params <- case$params
  if (!is.null(params$threshold)) {
    # A case may give the threshold as the string "Infinity" (JSON has no infinity).
    params$threshold <- as.numeric(params$threshold)
  }

  if (op == "interpolate_nan") {
    return(run_interpolate_nan(case))
  }

  if (op == "repair") {
    sax_string <- load_sax_string(case, root)
    grammar <- str_to_repair_grammar(sax_string)
    result <- repair_rules_from_grammar(grammar)
    result$input <- sax_string
    return(result)
  }

  if (op == "sequitur") {
    sax_string <- load_sax_string(case, root)
    grammar <- str_to_sequitur_grammar(sax_string)
    result <- repair_rules_from_grammar(grammar)
    result$input <- sax_string
    return(result)
  }

  if (op == "saxvsm_classify") {
    return(run_saxvsm_classify(case, root))
  }

  if (op == "saxvsm_cosine") {
    bags <- lapply(params$train_bags, wordbag_from_list)
    tfidf <- bags_to_tfidf(bags)
    res <- cosine_sim(list(bag = wordbag_from_list(params$test_bag), tfidf = tfidf))
    cos_map <- setNames(as.list(as.numeric(res$cosines)), res$classes)
    return(list(cosines = cos_map))
  }

  series <- load_series(case, root)

  if (op == "rra_discord") {
    seed <- if (is.null(params$seed)) -1L else as.integer(params$seed)
    grammar <- if (is.null(params$grammar)) "repair" else params$grammar
    discords <- find_discords_rra(
      series,
      params$window,
      params$paa,
      params$alphabet,
      nr_strategy_r(params$nr_strategy),
      params$threshold,
      params$num_discords,
      seed,
      grammar = grammar
    )
    hot <- find_discords_hotsax(
      series,
      params$window,
      params$paa,
      params$alphabet,
      params$threshold,
      1L
    )
    # No discord is a valid answer (a repeated pattern); the checks that need
    # top_discord or hotsax_top_position fail when they are missing.
    spans <- lapply(seq_len(nrow(discords)), function(i) {
      list(start = as.integer(discords$start[i]), end = as.integer(discords$end[i]))
    })
    result <- list(rra_discords = spans)
    if (length(spans) > 0) {
      result$top_discord <- spans[[1]]
    }
    if (nrow(hot) > 0) {
      result$hotsax_top_position <- as.integer(hot$position[1])
    }
    return(result)
  }

  if (op == "discord_bruteforce") {
    discords <- find_discords_brute_force(
      series,
      params$window,
      params$num_discords,
      params$threshold
    )
    rows <- lapply(seq_len(nrow(discords)), function(i) {
      list(
        position = as.integer(discords$position[i]),
        nn_distance = as.numeric(discords$nn_distance[i])
      )
    })
    return(list(discords = rows))
  }

  if (op == "discord_hotsax") {
    discords <- find_discords_hotsax(
      series,
      params$window,
      params$paa,
      params$alphabet,
      params$threshold,
      params$num_discords
    )
    rows <- lapply(seq_len(nrow(discords)), function(i) {
      list(
        position = as.integer(discords$position[i]),
        nn_distance = as.numeric(discords$nn_distance[i])
      )
    })
    return(list(discords = rows))
  }

  if (op == "sax_via_window") {
    sax <- sax_via_window(
      series,
      params$window,
      params$paa,
      params$alphabet,
      nr_strategy_r(params$nr_strategy),
      params$threshold
    )
    indices <- sort(as.integer(names(sax)))
    windows <- lapply(indices, function(index) {
      list(index = index, word = sax[[as.character(index)]])
    })
    return(list(sax_windows = windows))
  }

  stop("unsupported operation: ", op, call. = FALSE)
}

# R has no invalid-argument error class, so every error is reported; verify_output.py
# checks it against expect.raises, whose message test tells a rejected argument from
# another failure.
result <- tryCatch(
  run_case(case, repo_root),
  error = function(e) {
    list(raised = list(type = class(e)[1], message = conditionMessage(e)))
  }
)
cat(toJSON(result, auto_unbox = TRUE, digits = 16, pretty = FALSE))
