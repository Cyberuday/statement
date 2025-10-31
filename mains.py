import pandas as pd
import streamlit as st
from io import BytesIO

st.set_page_config(page_title="Transaction Statement Checker", layout="wide")

st.title("💳 Automated Transaction Statement Verifier")

st.write("""
Upload your transaction Excel file.  
The app will:
1. Normalize column names  
2. Calculate balance differences  
3. Detect mismatches  
4. Check **true duplicates** (same transaction ID *and* same Debit/Credit type)  
5. Generate a summary statement  
6. Allow you to download the verified Excel file
""")

uploaded_file = st.file_uploader("📂 Upload Excel File", type=["xlsx", "xls"])

if uploaded_file:
    try:
        # --- Read Excel file ---
        df = pd.read_excel(uploaded_file)

        st.subheader("📊 Raw Data Preview")
        st.dataframe(df.head())

        # --- Normalize column names ---
        df.columns = (
            df.columns.str.strip()
            .str.lower()
            .str.replace("&", "and")
            .str.replace(" ", "_")
        )

        # --- Map columns to standard names ---
        rename_map = {
            "date_and_time": "DateTime",
            "date_&_time": "DateTime",
            "dateand_time": "DateTime",
            "date&time": "DateTime",
            "date_time": "DateTime",
            "merchant_name": "Merchant_Name",
            "merchant": "Merchant_Name",
            "order_id": "Order_ID",
            "transaction_id": "Transaction_ID",
            "opening_balance": "Opening_Balance",
            "open_balance": "Opening_Balance",
            "close_balance": "Closing_Balance",
            "closing_balance": "Closing_Balance",
            "amount": "Amount",
            "fee": "Fee",
            "debit": "Debit",
            "credit": "Credit",
            "topup": "Topup",
            "reversal": "Reversal",
            "remark": "Remark"
        }

        df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns}, inplace=True)

        # --- Ensure required columns exist ---
        required_cols = [
            "DateTime", "Merchant_Name", "Order_ID", "Transaction_ID",
            "Opening_Balance", "Closing_Balance", "Amount", "Fee",
            "Debit", "Credit"
        ]
        missing_cols = [col for col in required_cols if col not in df.columns]

        if missing_cols:
            st.error(f"❌ Missing required columns: {', '.join(missing_cols)}")
        else:
            # --- Replace missing optional columns with zeros ---
            for col in ["Topup", "Reversal"]:
                if col not in df.columns:
                    df[col] = 0

            # --- Ensure numeric columns ---
            for col in ["Opening_Balance", "Closing_Balance", "Debit", "Credit", "Fee", "Topup", "Reversal"]:
                df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

            # --- Warn if zero balances ---
            if df["Opening_Balance"].iloc[0] == 0 or df["Closing_Balance"].iloc[-1] == 0:
                st.warning("⚠️ Opening or Closing Balance has zero value — please verify the data.")

            # --- Row-to-row difference ---
            df["Next_Opening_Balance"] = df["Opening_Balance"].shift(-1)
            df["Row_Difference"] = df["Next_Opening_Balance"] - df["Closing_Balance"]
            df["Row_Diff_Check"] = df["Row_Difference"].apply(
                lambda x: "Mismatch" if pd.notnull(x) and abs(x) > 0.01 else "OK"
            )

            # --- Balance difference ---
            df["Balance_Difference"] = df["Closing_Balance"] - (
                df["Opening_Balance"] + df["Credit"] + df["Topup"] + df["Reversal"] - df["Debit"] - df["Fee"]
            )
            df["Balance_Check"] = df["Balance_Difference"].apply(
                lambda x: "Mismatch" if abs(x) > 0.01 else "OK"
            )

            # --- Improved Duplicate Logic ---
            # A transaction is duplicate if it shares the same Transaction_ID and same Debit/Credit type.
            # We create a helper column to categorize transaction type.
            df["Txn_Type"] = df.apply(
                lambda x: "Credit" if x["Credit"] > 0 else ("Debit" if x["Debit"] > 0 else "Other"),
                axis=1
            )

            df["Duplicate_Check"] = df.duplicated(
                subset=["Transaction_ID", "Txn_Type"], keep=False
            )
            df["Duplicate_Check"] = df["Duplicate_Check"].replace(
                {True: "Duplicate", False: "Unique"}
            )

            # --- Option to auto-fix mismatches ---
            if st.checkbox("🧮 Auto-fix Mismatches (Recalculate Closing Balance)"):
                df.loc[df["Balance_Check"] == "Mismatch", "Closing_Balance"] = (
                    df["Opening_Balance"] + df["Credit"] + df["Topup"] + df["Reversal"] - df["Debit"] - df["Fee"]
                )
                df["Balance_Difference"] = df["Closing_Balance"] - (
                    df["Opening_Balance"] + df["Credit"] + df["Topup"] + df["Reversal"] - df["Debit"] - df["Fee"]
                )
                df["Balance_Check"] = df["Balance_Difference"].apply(
                    lambda x: "Mismatch" if abs(x) > 0.01 else "OK"
                )

            # --- Summary Calculation ---
            opening_balance = df["Opening_Balance"].iloc[0]
            closing_balance = df["Closing_Balance"].iloc[-1]
            total_debit = df["Debit"].sum()
            total_credit = df["Credit"].sum()
            total_topup = df["Topup"].sum() if "Topup" in df.columns else 0
            total_reversal = df["Reversal"].sum() if "Reversal" in df.columns else 0

            difference = (opening_balance + total_credit + total_topup + total_reversal) - (total_debit + closing_balance)

            summary_data = {
                "Opening_Balance": opening_balance,
                "Closing_Balance": closing_balance,
                "Total_Debit": total_debit,
                "Total_Credit": total_credit,
                "Topup": total_topup,
                "Reversal": total_reversal,
                "Difference": difference
            }

            st.subheader("📄 Summary Statement")
            st.write(pd.DataFrame([summary_data]))

            # --- Summary metrics ---
            st.subheader("📋 Summary Report")
            mismatches = (df["Balance_Check"] == "Mismatch").sum()
            row_mismatch = (df["Row_Diff_Check"] == "Mismatch").sum()
            duplicates = (df["Duplicate_Check"] == "Duplicate").sum()

            st.metric("Total Rows", len(df))
            st.metric("Row-to-Row Mismatches", row_mismatch)
            st.metric("Balance Mismatches", mismatches)
            st.metric("True Duplicate Transactions", duplicates)

            # --- Tabs for data views ---
            tab1, tab2, tab3, tab4 = st.tabs([
                "✅ All Data", "⚠️ Row-to-Row Differences", "💰 Balance Mismatches", "📄 Duplicates"
            ])

            with tab1:
                st.dataframe(df)

            with tab2:
                st.dataframe(df[df["Row_Diff_Check"] == "Mismatch"])

            with tab3:
                st.dataframe(df[df["Balance_Check"] == "Mismatch"])

            with tab4:
                # Only show transactions flagged as duplicate
                st.dataframe(df[df["Duplicate_Check"] == "Duplicate"])

            # --- Append summary row ---
            summary_row = pd.DataFrame([{
                "DateTime": "SUMMARY",
                "Opening_Balance": opening_balance,
                "Closing_Balance": closing_balance,
                "Debit": total_debit,
                "Credit": total_credit,
                "Topup": total_topup,
                "Reversal": total_reversal,
                "Balance_Difference": difference
            }])

            export_df = pd.concat([df, summary_row], ignore_index=True)

            # --- Download verified Excel ---
            output = BytesIO()
            export_df.to_excel(output, index=False, engine="openpyxl")
            processed_data = output.getvalue()

            st.download_button(
                label="📥 Download Verified Excel File (with Summary)",
                data=processed_data,
                file_name="verified_statement_with_summary.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

    except Exception as e:
        st.error(f"Error processing file: {e}")
