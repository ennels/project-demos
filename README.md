# project-demos

Python labs from my AI & Cloud Computing AAS at the College of Western Idaho. Most of it comes from AICC 210 (Machine Learning). There's also a data mining project from AICC 170 and assignments from AICC 120 (Python for Data Analysis). Fall 2026 added agent and RAG projects from AICC 230 and a computer vision lab from AICC 250. Each folder has its own code, data, plots, and dependency list, so every lab runs by itself and you only install what that lab uses.

```
cd "machine-learning/SVM"
pip install -r requirements.txt
python "SVM Lab (Wisconsin Breast Cancer).py"
```

With [uv](https://docs.astral.sh/uv/), `uv run "SVM Lab (Wisconsin Breast Cancer).py"` builds the lab's environment and runs it in one step. The AICC 120 assignments only use the standard library, so they need no installs. The AICC 230 projects also need [Ollama](https://ollama.com), and the research agent needs MariaDB. Their READMEs have the steps.

## AI Agents & RAG (AICC 230)

### [Local Research Agent](ai-agents/local-research-agent)
My course final. A command-line agent that answers questions about a set of PDFs, with everything running on my own machine. `qwen2.5` in Ollama calls a `semantic_search` tool on my MCP server, which runs a nearest-neighbor query on a MariaDB `VECTOR(768)` index. The loop stops after 6 rounds, and the prompt tells the model to say so when the documents don't hold the answer.

### [MCP RAG Server](ai-agents/mcp-rag-server)
An MCP server with three tools: a web search with a PDF-only mode, a PDF ingester, and a retrieval query on ChromaDB. The client finds three PDFs for a question, stores them, pulls the five closest chunks, and has a local model answer with numbered citations. It builds on the web-search server from the lab before it.

## Computer Vision (AICC 250)

### [Transfer Learning to ONNX: Animals-10](computer-vision/transfer-learning-onnx)
I fine-tuned ResNet-18 on Animals-10 for 3 epochs and got 96.9% test accuracy. Then I exported the model to ONNX and ran it in OpenCV 5 without PyTorch, where it got 16 of 16 cat and dog photos right. The README also shows my first run, which got 0 of 16 because my label list was in the wrong order.

## Machine Learning (AICC 210)

### [Bike Sharing: Wide & Deep Networks](machine-learning/Bike%20Sharing)
Wide & Deep networks on the UCI Bike Sharing data, ported from a classifier my instructor gave us. On 731 daily rows the deep part alone did better (R² 0.916 vs. 0.901). On 17,379 hourly rows Wide & Deep reached R² 0.936, level with gradient-boosted trees at 0.937.

### [SVM: Wisconsin Breast Cancer](machine-learning/SVM)
Predicts whether a tumor is malignant or benign. It uses the two features most correlated with the diagnosis, worst concave points and worst perimeter. I trained a linear SVM and an RBF SVM on a stratified 80/20 split and plotted both decision boundaries. Linear got 95.6% accuracy and RBF got 96.5%, with 0.95 recall on malignant cases.

### [MNIST: KNN Classifier](machine-learning/MNIST)
KNN on the full 70k MNIST set. I dropped the border pixels that never change, grid-searched k and the weighting with 3-fold CV, then tested on the standard 10k split. The best setup was k=4 with distance weighting, at just over 97%. The same folder has a second lab, `ClassifyPerformance.py`, which covers logistic regression with stratified 5-fold CV, precision/recall curves, and a dummy classifier as a baseline.

### [Regression & Classification ("Triple Threat")](machine-learning/Regression%20%26%20Classification)
Three datasets in one lab. For salary vs. experience and the possum body measurements, I used polynomial regression and picked the degree with cross-validation. For the mushroom dataset (edible or poisonous), I compared logistic regression against a decision tree. It includes correlation heatmaps, fit curves, and the tree plot.

### [Rakhi Sales](machine-learning/Rakhi%20Sales)
I cleaned the Delhi Rakhi sales data, checked correlations, and fit a polynomial regression that predicts sales from customer visits. The plot shows the fitted equation, and R², RMSE, and MAE print to the terminal.

### [Ice Cream Sales](machine-learning/Ice%20Cream%20Sales)
I rewrote a polynomial regression tutorial as a single reusable function. Then I fit sales vs. temperature at degrees 1, 2, 10, and 20 to show what underfitting and overfitting look like.

### [Basic Linear Regression](machine-learning/Basic%20Linear%20Regression)
My first regression lab: preview the data, check for outliers with IQR, handle missing values, fit, and evaluate.

### [Spotify Stats](machine-learning/Spotify%20Stats)
Preprocessing practice on Spotify track data. It covers finding missing values, ordinal/boolean/one-hot encoding, choosing features, splitting, and scaling.

## Data Mining (AICC 170)

### [Weather Station Analysis](data-mining/weather-station-analysis)
Answered seven questions about weather station data. Each one gets its own SQL query (GROUP BY, HAVING, aggregates) and a seaborn chart: box, violin, regression, or grouped bar. I wrote it against MariaDB, but should also run on SQLite with no setup.

## Python for Data Analysis (AICC 120)

- [A11: Cleaning Data](data-analysis/Project%20Submissions/A11_CleaningData). Replaces the zeros in a 10×10 matrix with each row's non-zero mean. It also has the extra-credit "shortened" version, which turned out to be the only one in the class that worked.
- [A10: Baseball Manager](data-analysis/Project%20Submissions/A10_UserInteractivity). A menu-driven CLI for adding, editing, and deleting players and their batting averages. It uses a Player class and saves to CSV.
- [A09: Files & Exceptions](data-analysis/Project%20Submissions/A09_FilesAndExceptions). Reads and writes user records as text and JSON, with exception handling.
- [A08: Classes](data-analysis/Project%20Submissions/A08_Classes). Employee and Manager classes that use inheritance, plus test scripts.
- [Misc Scripts](data-analysis/Misc%20Scripts). Basics like lists, dicts, and conditionals. Also a quiz appeal I wrote as runnable Python, which got me full credit.

I add new labs every semester. The latest are the AICC 230 and AICC 250 projects from Fall 2026.
