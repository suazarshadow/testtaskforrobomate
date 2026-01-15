import requests
import pandas as pd
from datetime import datetime, timedelta

import os
from dotenv import load_dotenv

# Load variables from the .env file
load_dotenv()

AIRTABLE_TOKEN = os.getenv('AIRTABLE_TOKEN')
BASE_ID = os.getenv('BASE_ID')
ORDER_TABLE = 'Orders'  
EMPLOYEES_TABLE = 'Employees'




import requests
import pandas as pd
from datetime import datetime, timedelta, timezone



def fetch_all_records(table_name):
    """Fetches all records from an Airtable table using pagination."""
    url = f"https://api.airtable.com/v0/{BASE_ID}/{table_name}"
    headers = {"Authorization": f"Bearer {AIRTABLE_TOKEN}"}
    all_records = []
    offset = None
    
    while True:
        params = {"offset": offset} if offset else {}
        response = requests.get(url, headers=headers, params=params)
        
        if response.status_code != 200:
            print(f"Error fetching {table_name}: {response.status_code} - {response.text}")
            return pd.DataFrame()
        
        data = response.json()
        for rec in data.get('records', []):
            # Combine the fields with the internal Airtable Record ID
            fields = rec['fields']
            fields['airtable_id'] = rec['id'] 
            all_records.append(fields)
            
        offset = data.get('offset')
        if not offset: break
            
    return pd.DataFrame(all_records)

def generate_report():
    # 1. Fetch Data
    print("Step 1: Fetching data from Airtable...")
    df_employees = fetch_all_records(EMPLOYEES_TABLE)
    df_orders = fetch_all_records(ORDER_TABLE)

    if df_orders.empty or df_employees.empty:
        print("Error: Could not retrieve data. Check your Table Names and Token.")
        return

    # 2. Map Employee IDs to Names/Emails
    # We check which column to use as the 'Name' (defaulting to name, then email)
    if 'name' in df_employees.columns:
        display_col = 'name'
    elif 'email' in df_employees.columns:
        display_col = 'email'
    else:
        display_col = 'employeeId'

    # Create a dictionary: { 'rec123...': 'John Doe' }
    name_map = dict(zip(df_employees['airtable_id'], df_employees[display_col]))

    # 3. Process Order Dates (Timezone Aware)
    df_orders['createdAt'] = pd.to_datetime(df_orders['createdAt'], utc=True)
    df_orders['lastModified'] = pd.to_datetime(df_orders['lastModified'], utc=True)
    
    now = datetime.now(timezone.utc)
    one_week_ago = now - timedelta(days=7)

    # 4. Clean Linked Fields
    # Airtable returns linked records as lists (e.g. ['rec123']). We convert to string.
    def get_real_name(val):
        rec_id = val[0] if isinstance(val, list) else val
        return name_map.get(rec_id, "Unknown Consultant")

    df_orders['consultant_name'] = df_orders['employeeId'].apply(get_real_name)

    # 5. Calculate Metrics
    # Metric A: New Requests
    new_reqs = df_orders[df_orders['createdAt'] >= one_week_ago]
    
    # Metric B: Closed Requests
    closed_reqs = df_orders[(df_orders['Status'] == 'Done') & (df_orders['lastModified'] >= one_week_ago)].copy()
    
    # Metric C: Avg Processing Time
    avg_time = 0
    if not closed_reqs.empty:
        closed_reqs['proc_time'] = (closed_reqs['lastModified'] - closed_reqs['createdAt']).dt.total_seconds() / 3600
        avg_time = closed_reqs['proc_time'].mean()

    # Metric D: Top 3 Consultants (Now using the mapped Name)
    print(closed_reqs)
    top_consultants = closed_reqs['consultant_name'].value_counts().head(3)

    # Metric E: Bonus - Backlog Size
    pending_count = len(df_orders[df_orders['Status'] != 'Done'])

    # 6. Build the final Report DataFrame
    report_data = {
        "Metric": [
            "Report Week Ending",
            "New Requests (Last 7 Days)",
            "Closed Requests (Last 7 Days)",
            "Avg Processing Time (Hours)",
            "Current Backlog (Pending)",
            "Top Consultant 1",
            "Top Consultant 2",
            "Top Consultant 3"
        ],
        "Value": [
            now.strftime("%Y-%m-%d"),
            len(new_reqs),
            len(closed_reqs),
            round(avg_time, 2),
            pending_count,
            top_consultants.index[0] if len(top_consultants) > 0 else "N/A",
            top_consultants.index[1] if len(top_consultants) > 1 else "N/A",
            top_consultants.index[2] if len(top_consultants) > 2 else "N/A"
        ]
    }

    report_df = pd.DataFrame(report_data)

    # 7. Save to CSV
    filename = f"Weekly_Report_{now.strftime('%Y%m%d')}.csv"
    report_df.to_csv(filename, index=False)
    
    print(f"\nSUCCESS: Report saved to {filename}")
    print("-" * 30)
    print(report_df.to_string(index=False))

if __name__ == "__main__":
    generate_report()