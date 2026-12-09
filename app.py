import os
import streamlit as st
import psycopg
import pandas as pd

# Establishes connection to database
def get_connection():
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "course_db"),
        user=os.getenv("DB_USER", "course_user"),
        password=os.getenv("DB_PASSWORD", "course_password")
    )


# Executes a parameterized SQL query so that streamlit can render it interactively.
def run_query(sql, params=()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)

            rows = cur.fetchall()
            columns = [desc[0] for desc in cur.description] if cur.description else []
            return pd.DataFrame(rows, columns=columns)

# Allows for writing actions to be commited from streamlit
def run_write_query(sql, params=()):
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            conn.commit()


# Everything else below sets up the user interface itself
st.title("NFL 2024 Stats DB Application")

# Displays all team information once you click on the button
st.header("Show All Team Information")
if st.button("Show Teams"):
    try:
        # Queries the team_information table in teams schema
        query_all = """
            SELECT *
            FROM teams.team_information
            ORDER BY id;
        """
        df_all = run_query(query_all)

        # Display record count and renders the table
        st.success(f"Retrieved {len(df_all)} records.")
        st.dataframe(df_all, use_container_width=True)
    except psycopg.Error as e:
        st.error(f"Could not retrieve team information from the database: {e}")

st.divider()

# Displays a bar graph of any average for any stat you want for teams
st.header("Team Averages Visualization")

# Defines selectable averages
metric_options = {
    "Average Points Scored": ("stats.game_score_information", "points_scored"),
    "Average Passing Yards": ("stats.game_offense_information", "passing_yards"),
    "Average Passing TDs": ("stats.game_offense_information", "passing_tds"),
    "Average Passing Air Yards": ("stats.game_offense_information", "passing_air_yards"),
    "Average Carries": ("stats.game_offense_information", "carries"),
    "Average Rushing Yards": ("stats.game_offense_information", "rushing_yards"),
    "Average Rushing TDs": ("stats.game_offense_information", "rushing_tds"),
    "Average Receptions": ("stats.game_offense_information", "receptions"),
    "Average Receiving Yards": ("stats.game_offense_information", "receiving_yards"),
    "Average Receiving TDs": ("stats.game_offense_information", "receiving_tds"),
    "Average Solo Tackles": ("stats.game_defense_information", "def_tackles_solo"),
    "Average Tackles for Loss": ("stats.game_defense_information", "def_tackles_for_loss"),
    "Average Forced Fumbles": ("stats.game_defense_information", "def_fumbles_forced"),
    "Average Sacks": ("stats.game_defense_information", "def_sacks"),
    "Average Sack Yards": ("stats.game_defense_information", "def_sack_yards"),
    "Average QB Hits": ("stats.game_defense_information", "def_qb_hits"),
    "Average Interceptions": ("stats.game_defense_information", "def_interceptions"),
    "Average Passes Defended": ("stats.game_defense_information", "def_pass_defended"),
    "Average Defensive TDs": ("stats.game_defense_information", "def_tds"),
}

selected_label = st.selectbox("Select Statistic to Compare", list(metric_options.keys()), key="viz_metric")
table_name, selected_col = metric_options[selected_label]

try:
    if selected_col == "points_scored":
        query_viz = """
            SELECT 
                team,
                ROUND(AVG(points)::numeric, 2) AS average_value
            FROM (
                SELECT winner_tie AS team, ptsw AS points
                FROM stats.game_score_information
                UNION ALL
                SELECT loser_tie AS team, ptsl AS points
                FROM stats.game_score_information
            ) AS all_scores
            GROUP BY team
            ORDER BY average_value DESC;
        """
    else:
        query_viz = f"""
            SELECT 
                team, 
                ROUND(AVG({selected_col})::numeric, 2) AS average_value
            FROM {table_name}
            GROUP BY team
            ORDER BY average_value DESC;
        """

    df_viz = run_query(query_viz)

    if df_viz.empty:
        st.info("No statistics available to visualize.")
    else:
        st.subheader(f"{selected_label} per Game")
        st.bar_chart(
            data=df_viz.set_index("team"),
            y="average_value",
            horizontal=True
        )

        st.subheader("Aggregated SQL Data")
        st.dataframe(df_viz, use_container_width=True)

except psycopg.Error as e:
    st.error(f"Could not generate visualization: {e}")

st.divider()

# Searching for the matchups of the season once given the team
st.header("Search Team Matchups")
team_input = st.text_input("Enter team abbreviation (e.g., KC, ARI, BUF)")
if st.button("Search"):
    try:
        # Queries the the view_full_team_matchups view in the stats schema
        query_search = """
            SELECT *
            FROM stats.view_full_team_matchups
            WHERE team_abr ILIKE %s
            ORDER BY date;
        """
        # Ensures no whitespace so matching can proceed correctly
        search_param = f"%{team_input.strip()}%"
        df_filtered = run_query(query_search, (search_param,))

        # Handles empty search results
        if df_filtered.empty:
            st.warning(f"No records found matching '{team_input}'.")
        else:
            st.dataframe(df_filtered, use_container_width=True)
    except psycopg.Error as e:
        st.error(f"Database search failed: {e}")

st.divider()

# Makes the three SQL operational actions into three vertical tabs
tab_add, tab_update, tab_delete = st.tabs(["Add Team", "Update Team", "Delete Team"])

# Add a new team to team_information
with tab_add:
    st.header("Add a New Team")
    with st.form("add_team_form"):
        # Asks for user input, whether through typed or selecting a box
        new_name = st.text_input("Team Name (e.g., Las Vegas Raiders)")
        new_abbr = st.text_input("Abbreviation (e.g., LVR)")
        new_conf = st.selectbox("Conference", ["AFC", "NFC"], key="add_conf")
        new_div = st.selectbox("Division", ["North", "South", "East", "West"], key="add_div")
        
        submit_button = st.form_submit_button("Insert Team Record")

        if submit_button:
            if not new_name or not new_abbr:
                st.warning("Please fill out both the Team Name and Abbreviation.")
            else:
                try:
                    query_insert = """
                        INSERT INTO teams.team_information (name, abbreviation, conference, division)
                        VALUES (%s, %s, %s, %s);
                    """
                    run_write_query(query_insert, (new_name, new_abbr.upper(), new_conf, new_div))
                    st.success(f"Successfully added **{new_name}** ({new_abbr.upper()})!")
                except Exception as e:
                    st.error(f"Database insert failed: {e}")

# Update a team from team_information
with tab_update:
    st.header("Update Team Information")
    try:
        # Gets all the teams in the system
        df_teams_update = run_query("SELECT abbreviation, name, conference, division FROM teams.team_information ORDER BY name;")
        
        if df_teams_update.empty:
            st.info("No teams available to update.")
        else:
            update_options = [f"{row.abbreviation} / {row.name}" for row in df_teams_update.itertuples()]
            selected_update_option = st.selectbox("Select Team to Update", update_options, key="update_select")
            
            selected_abbr = selected_update_option.split(" / ")[0]
            current_row = df_teams_update[df_teams_update['abbreviation'] == selected_abbr].iloc[0]
            
            with st.form("update_team_form"):
                st.write(f"Editing details for: **{current_row['name']}** ({selected_abbr})")
                
                updated_name = st.text_input("Team Name", value=current_row['name'])
                
                col1, col2 = st.columns(2)
                with col1:
                    conf_list = ["AFC", "NFC"]
                    default_conf_idx = conf_list.index(current_row['conference']) if current_row['conference'] in conf_list else 0
                    updated_conf = st.selectbox("Conference", conf_list, index=default_conf_idx, key="up_conf")
                with col2:
                    div_list = ["North", "South", "East", "West"]
                    default_div_idx = div_list.index(current_row['division']) if current_row['division'] in div_list else 0
                    updated_div = st.selectbox("Division", div_list, index=default_div_idx, key="up_div")
                
                update_submit = st.form_submit_button("Save Changes")
                
                if update_submit:
                    try:
                        query_update = """
                            UPDATE teams.team_information
                            SET name = %s, conference = %s, division = %s
                            WHERE abbreviation = %s;
                        """
                        run_write_query(query_update, (updated_name, updated_conf, updated_div, selected_abbr))
                        st.success(f"Successfully updated team **{selected_abbr}**!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Database update failed: {e}")
    except Exception as e:
        st.error(f"Could not load team list for updates: {e}")

# Delete a team from team_information
with tab_delete:
    st.header("Delete a Team Record")
    try:
        # Gets all the teams in the system
        df_teams = run_query("SELECT abbreviation, name FROM teams.team_information ORDER BY name;")
        
        if df_teams.empty:
            st.info("No teams available to delete.")
        else:
            # Asks for confirmation before deleting a team
            team_options = [f"{row.abbreviation} / {row.name}" for row in df_teams.itertuples()]
            selected_option = st.selectbox("Select Team to Delete", team_options, key="del_select")
            
            confirm_delete = st.checkbox("I understand this will permanently remove the team from the database.", key="del_check")
            
            if st.button("Delete Selected Team", type="primary"):
                if not confirm_delete:
                    st.warning("Please check the confirmation box before deleting.")
                else:
                    target_abbr = selected_option.split(" / ")[0]
                    try:
                        query_delete = """
                            DELETE FROM teams.team_information
                            WHERE abbreviation = %s;
                        """
                        run_write_query(query_delete, (target_abbr,))
                        st.success(f"Successfully deleted team with abbreviation **{target_abbr}**!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Database delete failed: {e}")
    except Exception as e:
        st.error(f"Could not load team list for deletion: {e}")