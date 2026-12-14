# Dynamic Binning For Data Streams

## Datasets
We use two smart meter datasets as data streams. The raw data is **not** part of this
repository; download it from the sources below.

| Dataset | Source | Files used | Where to put them | Loaded by |
|---|---|---|---|---|
| WPuQ (38 households, Lower Saxony, Germany) | Zenodo [^wpuq] | `2019_data_15min.hdf5`, `2020_data_15min.hdf5` | `data/` | `load_wpuq.py` → `load_wpuq()` |
| London Smart Grid Household Energy Usage | Kaggle [^london] | `energy_consumption_dataset_london.csv` | downloaded automatically | `load_london.py` → `load_london()` |


**WPuQ:** We use the files with 15-minute resolution of the years 2019 and 2020.
Download them manually from Zenodo and place them in the `data/` folder.
`load_wpuq()` returns the data as `(time, household_id, energy_kWh)` tuples
(daily energy per household by default).

**London:** The dataset is downloaded automatically via `kagglehub` when calling
`load_london()`. It returns `(time, user_id, energy_kWh)` tuples, one per day and household.

[^wpuq]: M. Schlemminger, T. Ohrdes, E. Schneider, and M. Knoop, "WPuQ". Zenodo, Nov. 05, 2021.
    doi: [10.5281/zenodo.5642902](https://doi.org/10.5281/zenodo.5642902).

[^london]: "London Smart Grid Household Energy Usage Dataset", Kaggle (user: zoya77).
    [kaggle.com/datasets/zoya77/london-smartgrid-household-energy-usage-dataset](https://www.kaggle.com/datasets/zoya77/london-smartgrid-household-energy-usage-dataset).

## Implementation of part 3 of the Algorithm of "Differential privacy histogram publishing method based on dynamic sliding window"
**Input:** Tuple of (time, personId, energyConsumption)
**Output:** histogram

K ... Number of cluster
M ... Maximum number of clusters

for K=1 --> M do  
    Cluster data through k-means++;  
    Calculate the SSE (square sum of errors) of clustering;  
end  
Draw the relationship graph of K and SSE;  
Obtain the optimal K value by calculating the adjacent slope change degree based on the graph;  
Select the clustering result corresponding to the optimal K for forming the group to be released;  
Add Laplace noise to the group for publishing histogram.

### k-means++ Algo
**Input:** All data points
**Output:** All selected centers
1. First center: choose the first cluster centrum random from the data points
2. Subsequent centers: For each remaining center:
    - calculate the distance from each data point to its nearest existing center
    - choose the next center with probability proportional to the square of this distance (square is important to ensure that point far from existing centers are much more likely to be chosen) $P(x)={(D(x)^2)\over(\sum_{x'}D(x')^2)}$
    - points farther from existing centers have a higher chance of being selected
3. Standard K-means: Once all k centers are initialized, procees with the standard K-means 


### k-means Algo
**Input:** All centers
**Output:** All clusters

1. Each data point is assigned to the nearest centroid
    - Distance between a data point x and a centroid c is calculated: $d(x,c)=\sqrt{\sum^n_{i=1}(x_i-c_i)^2}$
2. After the assignment, we recalculate the centroid of each cluster by averaging the points within it
    - the mean of a centroid is calculated: $c_j={1\over|C_j|} \sum_{x_i \in C_j} x_i$
3. Repeat this process until the centroids no longer change or the maximum number of iterations is reached


## Our implementation
**Input:** Tuple of (time, personId, energyConsumption)
**Output:** histogram

### Variables
maxClusters ... Maximum number of clusters
wholeDomain ... complete x-axis
threshold ... to define when a new intervall calculation is needed
windowSize ... size of the window
currentPlace ... current time position

### Overall funktion
calculate the current window
preprocess stream to get the numeric values 
calculate the noisy histogram
while we are not at the end of the stream
    calculate noisy histogram for next window
    compare to histogram from window before
    if distance under the threshold --> output old histogram
    if distance over the threshold --> output new histogram
    shift window one step

### Calculation of a new noisy histogram
for K=1 --> M do  
    Cluster data through k-means++;  
    Calculate the SSE (square sum of errors) of clustering;  
end  
Draw the relationship graph of K and SSE;  
Obtain the optimal K value by calculating the adjacent slope change degree based on the graph;  
Select the clustering result corresponding to the optimal K for forming the group to be released; 
Fill gaps with intervalls to get a complete range. 
Add by coin choice a 1 size intervall into every filling intervalls to divide the intervalls.
Add Laplace noise to the group for publishing histogram.

### Distance calculation of two histogramms

We check distribution of a histogram by calculate the percentage of each bin to the total count of datapoints.
By using theTotal Variation Distance (TVD): $1/2 * \sum((\abs p_2 -p_1)) we calculate the shift from the older hist to the newer.
We define a threshold. If this threshold is reached we need to recalculate the Intervalls for the new histogram. If not we output the histogram with the old bins.