# app.py
import streamlit as st
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score, mean_absolute_error
import plotly.graph_objects as go

st.set_page_config(layout="wide", page_title="Dynamic Pricing Model")
st.title("🚗 Dynamic Pricing Model — Cleaned & Fixed")

# ---------------------------
# Load data
# ---------------------------
@st.cache_data
def load_data(path="dynamic_pricing.csv"):
    df = pd.read_csv(path)
    return df

try:
    data = load_data("dynamic_pricing.csv")
except FileNotFoundError:
    st.error("File dynamic_pricing.csv not found in current folder.")
    st.stop()

st.markdown("### Raw data (first 5 rows)")
st.dataframe(data.head())

# ---------------------------
# Ensure numeric columns are numeric
# ---------------------------
st.markdown("### Data types before cleaning")
st.write(data.dtypes)

# Columns we expect to be numeric (adjust if your CSV uses different names)
expected_numeric = [
    "Number_of_Riders",
    "Number_of_Drivers",
    "Expected_Ride_Duration",
    "Historical_Cost_of_Ride"
]

for col in expected_numeric:
    if col in data.columns:
        data[col] = pd.to_numeric(data[col], errors="coerce")

# Fill or drop missing values sensibly
# Fill numeric missing values with column mean
numeric_cols = data.select_dtypes(include=[np.number]).columns.tolist()
data[numeric_cols] = data[numeric_cols].fillna(data[numeric_cols].mean())

# Fill categorical missing values with mode
categorical_cols = data.select_dtypes(include=["object", "category"]).columns.tolist()
for c in categorical_cols:
    if data[c].isnull().any():
        data[c] = data[c].fillna(data[c].mode().iloc[0])

st.markdown("### Data types after cleaning")
st.write(data.dtypes)

# ---------------------------
# Create demand & supply multipliers (robust to small datasets)
# ---------------------------
# Use percentiles carefully (if dataset is small, percentiles still work)
high_demand_pct = 75
low_demand_pct = 25
high_supply_pct = 75
low_supply_pct = 25

# Protect against missing numeric columns
if "Number_of_Riders" in data.columns and "Number_of_Drivers" in data.columns:
    riders_arr = data["Number_of_Riders"].to_numpy(dtype=float)
    drivers_arr = data["Number_of_Drivers"].to_numpy(dtype=float)

    p_high_riders = np.percentile(riders_arr, high_demand_pct)
    p_low_riders = np.percentile(riders_arr, low_demand_pct)
    p_high_drivers = np.percentile(drivers_arr, high_supply_pct)
    p_low_drivers = np.percentile(drivers_arr, low_supply_pct)

    # avoid division by zero
    p_high_riders = p_high_riders if p_high_riders != 0 else 1.0
    p_low_riders = p_low_riders if p_low_riders != 0 else 1.0
    p_high_drivers = p_high_drivers if p_high_drivers != 0 else 1.0
    p_low_drivers = p_low_drivers if p_low_drivers != 0 else 1.0

    data["demand_multiplier"] = np.where(
        data["Number_of_Riders"] > p_high_riders,
        data["Number_of_Riders"] / p_high_riders,
        data["Number_of_Riders"] / p_low_riders,
    )

    data["supply_multiplier"] = np.where(
        data["Number_of_Drivers"] > p_high_drivers,
        data["Number_of_Drivers"] / p_high_drivers,
        data["Number_of_Drivers"] / p_low_drivers,
    )
else:
    st.error("Required columns Number_of_Riders and Number_of_Drivers not found.")
    st.stop()

# ---------------------------
# Adjusted ride cost calculation (robust)
# ---------------------------
demand_threshold_high = 1.5
demand_threshold_low = 0.75
supply_threshold_high = 0.75
supply_threshold_low = 1.5

# Make sure multipliers are numeric arrays
dm = data["demand_multiplier"].astype(float).to_numpy()
sm = data["supply_multiplier"].astype(float).to_numpy()
hc = data["Historical_Cost_of_Ride"].astype(float).to_numpy()

# Elementwise max operations
# inner_max = np.maximum(sm, supply_threshold_high)
# combine = np.maximum(dm, demand_threshold_low * inner_max)
# adjusted_cost = hc * combine

inner_max = np.maximum(sm, supply_threshold_high)
combine = np.maximum(dm, demand_threshold_low * inner_max)
adjusted_cost = hc * combine

data["adjusted_ride_cost"] = adjusted_cost

# Compute profit percentage
# protect divide by zero
with np.errstate(divide="ignore", invalid="ignore"):
    data["profit_percentage"] = ((data["adjusted_ride_cost"] - data["Historical_Cost_of_Ride"]) /
                                 data["Historical_Cost_of_Ride"]) * 100
data["profit_percentage"] = data["profit_percentage"].replace([np.inf, -np.inf], 0).fillna(0)

# ---------------------------
# Show summary stats & pie chart
# ---------------------------
profit_rides = data[data["profit_percentage"] > 0]
loss_rides = data[data["profit_percentage"] <= 0]

st.markdown("### Profit vs Loss summary")
st.metric("Profit rides", len(profit_rides))
st.metric("Loss rides", len(loss_rides))

labels = ["Profit Rides", "Loss Rides"]
values = [len(profit_rides), len(loss_rides)]
fig_pie = go.Figure(data=[go.Pie(labels=labels, values=values, hole=0.4)])
fig_pie.update_layout(title="Profit vs Loss (by adjusted pricing)", title_x=0.5)
st.plotly_chart(fig_pie, use_container_width=True)

# ---------------------------
# Preprocess categorical variables (Vehicle_Type -> dummies)
# ---------------------------
df_model = data.copy()

if "Vehicle_Type" in df_model.columns:
    df_model = pd.get_dummies(df_model, columns=["Vehicle_Type"], prefix="Vehicle_Type", drop_first=False)

# Build feature list
base_features = ["Number_of_Riders", "Number_of_Drivers", "Expected_Ride_Duration"]
vehicle_type_cols = [c for c in df_model.columns if c.startswith("Vehicle_Type_")]
feature_columns = [c for c in base_features if c in df_model.columns] + vehicle_type_cols

# Make sure target exists
if "adjusted_ride_cost" not in df_model.columns:
    st.error("adjusted_ride_cost not computed.")
    st.stop()

# Drop rows with NaNs in features/target after previous cleaning (should be minimal)
df_model = df_model.dropna(subset=feature_columns + ["adjusted_ride_cost"])

st.markdown("### Model features and target")
st.write("Features used:", feature_columns)
st.dataframe(df_model[feature_columns + ["adjusted_ride_cost"]].head())

# ---------------------------
# Train/test split and model training
# ---------------------------
X = df_model[feature_columns]
y = df_model["adjusted_ride_cost"].astype(float)

X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

model = RandomForestRegressor(n_estimators=100, random_state=42)
model.fit(X_train, y_train)

y_pred = model.predict(X_test)

st.markdown("### Model performance on holdout test set")
st.write(f"R2: {r2_score(y_test, y_pred):.4f}")
st.write(f"MAE: {mean_absolute_error(y_test, y_pred):.4f}")

# Scatter actual vs predicted
fig_scatter = go.Figure()
fig_scatter.add_trace(go.Scatter(x=y_test, y=y_pred, mode="markers", name="Actual vs Predicted"))
min_val = min(y_test.min(), y_pred.min())
max_val = max(y_test.max(), y_pred.max())
fig_scatter.add_trace(go.Line(x=[min_val, max_val], y=[min_val, max_val], name="Ideal", line=dict(color="red")))
fig_scatter.update_layout(title="Actual vs Predicted", xaxis_title="Actual Price", yaxis_title="Predicted Price")
st.plotly_chart(fig_scatter, use_container_width=True)

# ---------------------------
# Interactive prediction UI
# ---------------------------
st.markdown("## 🔮 Predict a price (use the trained RF model)")

col1, col2, col3 = st.columns(3)
with col1:
    num_riders = st.number_input("Number of Riders", min_value=0, max_value=1000, value=50, step=1)
    num_drivers = st.number_input("Number of Drivers", min_value=0, max_value=1000, value=25, step=1)
with col2:
    expected_duration = st.number_input("Expected Ride Duration (minutes)", min_value=1, max_value=2000, value=30, step=1)
    vehicle_type_choice = st.selectbox("Vehicle Type", options=["Auto-detect"] + sorted(
        [vt.replace("Vehicle_Type_", "") for vt in vehicle_type_cols]) if vehicle_type_cols else ["Economy", "Premium"])
with col3:
    run_predict = st.button("Predict Price")

# Prepare input row with same columns as model expects
if run_predict:
    input_row = {c: 0 for c in feature_columns}
    if "Number_of_Riders" in input_row:
        input_row["Number_of_Riders"] = num_riders
    if "Number_of_Drivers" in input_row:
        input_row["Number_of_Drivers"] = num_drivers
    if "Expected_Ride_Duration" in input_row:
        input_row["Expected_Ride_Duration"] = expected_duration

    # Fill vehicle type dummies
    # If user selected Auto-detect, choose most common vehicle in dataset
    if vehicle_type_cols:
        if vehicle_type_choice == "Auto-detect":
            # find the vehicle_type column with highest mean (proxy most present)
            vc_counts = df_model[vehicle_type_cols].sum()
            top_col = vc_counts.idxmax()
            input_row[top_col] = 1
        else:
            colname = f"Vehicle_Type_{vehicle_type_choice}"
            if colname in input_row:
                input_row[colname] = 1
            else:
                # if unseen vehicle type, leave all zeros
                st.warning(f"Vehicle type column {colname} not found in training data. Using default encoding.")
    # Predict
    input_df = pd.DataFrame([input_row], columns=feature_columns)
    pred_price = model.predict(input_df)[0]
    st.success(f"✅ Predicted Price: ₹{pred_price:.2f}")

# ---------------------------
# Optional: show processed dataset
# ---------------------------
with st.expander("Show processed dataset (first 200 rows)"):
    st.dataframe(data.head(200))

st.caption("Tip: Run this app with `streamlit run app.py`")
