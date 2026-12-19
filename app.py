import json
import sqlite3
import uuid
from datetime import date
from dataclasses import asdict

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

import db
import creative_strategy
import hindsight_service


load_dotenv()
st.set_page_config(
    page_title="EchoPilot | Client-aware marketing memory",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    :root {
        --ink: #172a3a;
        --muted: #647789;
        --teal: #087e83;
        --teal-light: #e6f4f2;
        --line: #e5ebef;
        --surface: #ffffff;
    }
    html, body, [class*="css"] {
        font-family: 'Segoe UI', sans-serif;
        color: var(--ink);
    }
    .stApp { background: #f5f8fa; }
    [data-testid="stSidebar"] {
        background: #102b3c;
        border-right: 1px solid #18384b;
    }
    [data-testid="stSidebar"] * { color: #eef5f7; }
    [data-testid="stSidebar"] [data-testid="stRadio"] label {
        padding: .3rem .1rem;
        font-weight: 500;
    }
    h1, h2, h3 { font-family: 'Segoe UI', sans-serif; letter-spacing: -.035em; }
    .eyebrow {
        color: var(--teal); text-transform: uppercase; letter-spacing: .14em;
        font-size: .73rem; font-weight: 700; margin-bottom: .45rem;
    }
    .hero {
        background: linear-gradient(115deg, #102b3c, #15596a);
        border-radius: 18px; padding: 1.65rem 1.8rem; color: white;
        margin-bottom: 1.2rem;
    }
    .hero h1 { color: white; margin: 0 0 .35rem; font-size: 2rem; }
    .hero p { color: #d0e3e8; margin: 0; max-width: 760px; }
    .metric-card, .content-card {
        border: 1px solid var(--line); background: var(--surface);
        border-radius: 14px; padding: 1rem 1.15rem; margin-bottom: .8rem;
    }
    .metric-label { color: var(--muted); font-size: .86rem; }
    .metric-value { font-family: 'Manrope', sans-serif; font-size: 1.7rem; font-weight: 700; }
    .status-pill {
        display: inline-block; border-radius: 999px; padding: .22rem .65rem;
        background: var(--teal-light); color: #08676c; font-size: .76rem; font-weight: 700;
    }
    div.stButton > button[kind="primary"] {
        background: var(--teal); border-color: var(--teal); border-radius: 9px;
    }
    div.stButton > button { border-radius: 9px; }
    </style>
    """,
    unsafe_allow_html=True,
)

try:
    db.init_db()
except sqlite3.Error:
    st.error("Could not initialize the local database. Check its availability and try again.")
    st.stop()


def client_label(client: dict[str, object]) -> str:
    return f"{client['name']} · {str(client['id'])[:8]}"


def choose_client(
    clients: list[dict[str, object]], label: str = "Client"
) -> dict[str, object]:
    clients_by_id = {str(client["id"]): client for client in clients}
    selected_id = st.selectbox(
        label,
        list(clients_by_id),
        format_func=lambda client_id: client_label(clients_by_id[client_id]),
        key=f"client_select_{label.lower().replace(' ', '_')}",
    )
    return clients_by_id[selected_id]


def memory_context(memories: list[hindsight_service.RecalledMemory]) -> str:
    if not memories:
        return "No relevant memories were returned by Hindsight for this request."
    return "\n".join(
        f"- [{memory.memory_type}] {memory.text}" for memory in memories
    )


def campaign_memory_content(campaign: dict[str, object]) -> str:
    return (
        f"Campaign: {campaign['name']} ({campaign['campaign_date']}). "
        f"Channel: {campaign['channel']}. Objective: {campaign['objective']}. "
        f"Content: {campaign['content_summary']}. "
        f"Performance observations: {campaign['performance_observations']}."
    )


def client_profile_memory_content(client: dict[str, object]) -> str:
    return (
        f"Client brand profile for {client['name']} in the {client['industry']} "
        f"industry. Description: {client['description']}. "
        f"Brand voice and preferences: {client['brand_voice']}. "
        f"Target audience: {client['target_audience']}. "
        f"Marketing goals: {client['marketing_goals']}."
    )


def feedback_memory_content(feedback: dict[str, object]) -> str:
    comment = str(feedback["comments"]).strip()
    detail = f" Marketer feedback: {comment}" if comment else ""
    return (
        f"A marketer rated an EchoPilot strategy '{feedback['rating']}'.{detail} "
        f"The strategy was for this brief: {feedback['brief']}."
    )


def show_cloud_error(action: str, exc: Exception) -> None:
    if isinstance(exc, sqlite3.Error):
        message = (
            "The local database could not complete this operation. Existing "
            "records were not deleted or overwritten."
        )
    else:
        message = hindsight_service.user_facing_error_message(exc)
    st.error(
        f"{action} failed. {message} Existing SQLite client and campaign "
        "records have not been deleted or overwritten."
    )


def retry_campaign_sync(campaign: dict[str, object]) -> None:
    client = db.get_client(str(campaign["client_id"]))
    if client is None:
        st.error("The campaign's client record could not be found.")
        return
    try:
        hindsight_service.retain_memory(
            str(client["bank_id"]),
            campaign_memory_content(campaign),
            f"Campaign history for {client['name']}",
        )
        db.mark_campaign_synced(int(campaign["id"]))
        st.success("Campaign history retained in this client's Hindsight bank.")
    except (
        hindsight_service.HindsightServiceError,
        RuntimeError,
        sqlite3.Error,
    ) as exc:
        show_cloud_error("Campaign memory sync", exc)


def retry_client_profile_sync(client: dict[str, object]) -> None:
    try:
        hindsight_service.retain_memory(
            str(client["bank_id"]),
            client_profile_memory_content(client),
            f"Brand profile and preferences for {client['name']}",
        )
        db.mark_client_profile_synced(str(client["id"]))
        st.success("Client brand profile retained in this client's memory bank.")
    except (
        hindsight_service.HindsightServiceError,
        RuntimeError,
        sqlite3.Error,
    ) as exc:
        show_cloud_error("Client profile memory sync", exc)


def retry_feedback_sync(feedback: dict[str, object]) -> None:
    client = db.get_client(str(feedback["client_id"]))
    if client is None:
        st.error("The feedback's client record could not be found.")
        return
    try:
        hindsight_service.retain_memory(
            str(client["bank_id"]),
            feedback_memory_content(feedback),
            f"Marketer learning for {client['name']}",
        )
        db.mark_feedback_synced(int(feedback["id"]))
        st.success("Feedback retained in this client's Hindsight bank.")
    except (
        hindsight_service.HindsightServiceError,
        RuntimeError,
        sqlite3.Error,
    ) as exc:
        show_cloud_error("Feedback memory sync", exc)


clients = db.list_clients()
with st.sidebar:
    st.markdown("## 📡 EchoPilot")
    st.caption("Client-aware campaign memory")
    section = st.radio(
        "Workspace",
        [
            "Dashboard",
            "Client Management",
            "Campaign History",
            "AI Content Strategy Agent",
            "Creative Strategy Studio",
            "Hindsight Memory Center",
            "Feedback and Learning",
        ],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption(f"{len(clients)} client{'s' if len(clients) != 1 else ''} in workspace")
    st.caption("Hindsight Cloud · SQLite")


def page_header(eyebrow: str, title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="hero">
            <div class="eyebrow" style="color:#80d2cf">{eyebrow}</div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_dashboard() -> None:
    page_header(
        "Agency workspace",
        "Campaign context, remembered.",
        "A clear view of client relationships, campaign history, and learned strategy.",
    )
    campaigns = db.list_campaigns()
    recommendations = db.list_recommendations()
    feedback = db.list_feedback()
    pending = sum(not row["memory_synced"] for row in db.list_campaigns())
    pending += sum(not row["memory_synced"] for row in db.list_feedback())
    pending += sum(not client["profile_memory_synced"] for client in clients)

    metrics = [
        ("Clients", len(clients)),
        ("Campaigns logged", len(campaigns)),
        ("Strategies generated", len(recommendations)),
        ("Memory syncs to retry", pending),
    ]
    columns = st.columns(4)
    for column, (label, value) in zip(columns, metrics):
        column.markdown(
            f'<div class="metric-card"><div class="metric-label">{label}</div>'
            f'<div class="metric-value">{value}</div></div>',
            unsafe_allow_html=True,
        )

    left, right = st.columns([1.2, 1])
    with left:
        st.subheader("Recent campaign history")
        if campaigns:
            for campaign in campaigns[:5]:
                client = db.get_client(str(campaign["client_id"]))
                sync_label = (
                    "Memory synced" if campaign["memory_synced"] else "Sync pending"
                )
                st.markdown(
                    f"**{campaign['name']}** · {campaign['channel']}  \n"
                    f"{client['name'] if client else 'Unknown client'} · "
                    f"{campaign['campaign_date']} · {sync_label}"
                )
                st.divider()
        else:
            st.info("Campaigns you log will appear here.")
    with right:
        st.subheader("Client portfolio")
        if clients:
            for client in clients:
                st.markdown(
                    f"**{client['name']}**  \n"
                    f"{client['industry']} · {client['target_audience']}"
                )
                st.divider()
        else:
            st.info("Add your first client to start building isolated memories.")
        st.caption(
            f"{len(feedback)} feedback item{'s' if len(feedback) != 1 else ''} "
            "captured for learning."
        )


def render_client_management() -> None:
    page_header(
        "Client portfolio",
        "Every brand gets its own memory.",
        "Add a client profile. EchoPilot creates a dedicated Hindsight memory bank "
        "before saving the profile locally.",
    )
    with st.form("add_client_form", clear_on_submit=True):
        name = st.text_input("Client or brand name *", max_chars=120)
        industry = st.text_input("Industry *", max_chars=120)
        description = st.text_area(
            "What does this client do? *", max_chars=1500, height=90
        )
        brand_voice = st.text_area(
            "Brand voice and preferences *", max_chars=1500, height=90
        )
        target_audience = st.text_area(
            "Target audience *", max_chars=1500, height=80
        )
        marketing_goals = st.text_area(
            "Marketing goals *", max_chars=1500, height=80
        )
        submitted = st.form_submit_button("Create client and memory bank", type="primary")

    if submitted:
        fields = [name, industry, description, brand_voice, target_audience, marketing_goals]
        if any(not field.strip() for field in fields):
            st.error("Please complete every required client profile field.")
        else:
            client_id = uuid.uuid4().hex
            bank_id = f"echopilot-client-{client_id}"
            background = (
                f"Marketing memory for {name.strip()} ({industry.strip()}). "
                f"Brand voice: {brand_voice.strip()} "
                f"Target audience: {target_audience.strip()} "
                f"Marketing goals: {marketing_goals.strip()}"
            )
            try:
                hindsight_service.create_client_bank(
                    bank_id, name.strip(), background
                )
            except (
                hindsight_service.HindsightServiceError,
                RuntimeError,
            ) as exc:
                show_cloud_error("Hindsight memory bank creation", exc)
            else:
                try:
                    db.add_client(
                        client_id=client_id,
                        bank_id=bank_id,
                        name=name.strip(),
                        industry=industry.strip(),
                        description=description.strip(),
                        brand_voice=brand_voice.strip(),
                        target_audience=target_audience.strip(),
                        marketing_goals=marketing_goals.strip(),
                    )
                except sqlite3.Error:
                    st.error(
                        "The Hindsight bank was created, but the local client "
                        "profile could not be saved. Existing client records were "
                        "not deleted or overwritten."
                    )
                else:
                    client = db.get_client(client_id)
                    if client is None:
                        st.error("The saved client profile could not be reloaded.")
                    else:
                        retry_client_profile_sync(client)
                    st.rerun()

    st.subheader("Clients")
    if not clients:
        st.info("No clients yet. Add one above to begin.")
        return
    for client in clients:
        with st.expander(f"{client['name']} · {client['industry']}"):
            st.write(client["description"])
            st.markdown(f"**Brand voice**  \n{client['brand_voice']}")
            st.markdown(f"**Target audience**  \n{client['target_audience']}")
            st.markdown(f"**Marketing goals**  \n{client['marketing_goals']}")
            if client["profile_memory_synced"]:
                st.markdown(
                    '<span class="status-pill">Profile memory synced</span>',
                    unsafe_allow_html=True,
                )
            else:
                st.warning("Profile saved; Hindsight profile memory sync is pending.")
                if st.button(
                    "Retry profile memory sync",
                    key=f"retry_profile_{client['id']}",
                ):
                    retry_client_profile_sync(client)
                    st.rerun()


def render_campaign_history() -> None:
    page_header(
        "Campaign archive",
        "Capture what happened.",
        "Log the campaign details and results your team will want EchoPilot to "
        "remember for this client.",
    )
    if not clients:
        st.info("Create a client first in Client Management.")
        return

    selected = choose_client(clients)
    with st.form("add_campaign_form", clear_on_submit=True):
        name = st.text_input("Campaign name *", max_chars=160)
        channel = st.selectbox(
            "Channel",
            ["Instagram", "TikTok", "LinkedIn", "Email", "Blog / SEO", "Paid search", "Other"],
        )
        objective = st.text_input("Campaign objective *", max_chars=500)
        content_summary = st.text_area(
            "What content or approach was used? *", max_chars=2000, height=110
        )
        performance = st.text_area(
            "Results and observations *",
            max_chars=2000,
            height=110,
            help="Include metrics if available, plus what worked or did not work.",
        )
        campaign_date = st.date_input("Campaign date", value=date.today())
        submitted = st.form_submit_button("Save campaign and teach memory", type="primary")

    if submitted:
        if any(
            not value.strip()
            for value in (name, objective, content_summary, performance)
        ):
            st.error("Please complete the required campaign fields.")
        else:
            try:
                campaign_id = db.add_campaign(
                    client_id=str(selected["id"]),
                    name=name.strip(),
                    channel=channel,
                    objective=objective.strip(),
                    content_summary=content_summary.strip(),
                    performance_observations=performance.strip(),
                    campaign_date=campaign_date.isoformat(),
                )
                campaign = next(
                    item
                    for item in db.list_campaigns(str(selected["id"]))
                    if item["id"] == campaign_id
                )
                retry_campaign_sync(campaign)
            except (sqlite3.Error, StopIteration):
                st.error(
                    "Could not complete the campaign save. Check the Campaign "
                    "Archive before retrying; existing data was not deleted."
                )

    st.subheader(f"History · {selected['name']}")
    history = db.list_campaigns(str(selected["id"]))
    if not history:
        st.info("No campaigns recorded for this client yet.")
    for campaign in history:
        with st.expander(
            f"{campaign['campaign_date']} · {campaign['name']} · {campaign['channel']}"
        ):
            st.markdown(f"**Objective:** {campaign['objective']}")
            st.markdown(f"**Approach:** {campaign['content_summary']}")
            st.markdown(f"**Results and observations:** {campaign['performance_observations']}")
            if campaign["memory_synced"]:
                st.markdown('<span class="status-pill">Memory synced</span>', unsafe_allow_html=True)
            else:
                st.warning("Saved in SQLite; Hindsight memory sync is pending.")
                if st.button("Retry memory sync", key=f"retry_campaign_{campaign['id']}"):
                    retry_campaign_sync(campaign)
                    st.rerun()


def render_strategy_agent() -> None:
    page_header(
        "Strategy studio",
        "Build on what worked.",
        "EchoPilot recalls this client's history, then asks Hindsight to reason "
        "over those memories before drafting a new direction.",
    )
    if not clients:
        st.info("Create a client first in Client Management.")
        return
    selected = choose_client(clients)
    st.markdown(
        f"**{selected['name']}** · {selected['brand_voice']}  \n"
        f"Audience: {selected['target_audience']}"
    )
    with st.form("strategy_form", clear_on_submit=False):
        brief = st.text_area(
            "What do you need a strategy for? *",
            max_chars=2000,
            height=140,
            placeholder="For example: a three-week launch campaign for a new product.",
        )
        submitted = st.form_submit_button(
            "Recall history and generate strategy", type="primary"
        )
    if submitted:
        if not brief.strip():
            st.error("Enter a campaign brief before requesting a strategy.")
        else:
            query = (
                f"For {selected['name']}, what past campaign results, audience "
                f"responses, brand preferences, and marketer feedback are most "
                f"relevant to this new brief: {brief.strip()}?"
            )
            try:
                memories = hindsight_service.recall_memories(
                    str(selected["bank_id"]), query
                )
                context = (
                    f"Client: {selected['name']} ({selected['industry']}).\n"
                    f"Description: {selected['description']}\n"
                    f"Brand voice: {selected['brand_voice']}\n"
                    f"Target audience: {selected['target_audience']}\n"
                    f"Marketing goals: {selected['marketing_goals']}\n"
                    f"New brief: {brief.strip()}\n"
                    "Memories actually recalled from this client's Hindsight bank:\n"
                    f"{memory_context(memories)}\n"
                    "Use the recalled history as evidence. Make clear when history "
                    "does not support a conclusion. Propose practical content "
                    "directions and explain how each relates to the client's past."
                )
                response = hindsight_service.reflect_on_memories(
                    str(selected["bank_id"]),
                    query=(
                        f"Develop a practical content strategy for {selected['name']} "
                        f"based on this new brief: {brief.strip()}. Give a concise "
                        "recommendation, suggested content ideas, and the reasoning "
                        "from past campaign evidence. Identify any uncertainty."
                    ),
                    context=context,
                )
                recommendation_id = db.add_recommendation(
                    client_id=str(selected["id"]),
                    brief=brief.strip(),
                    response=response,
                    recalled_memories=json.dumps(
                        [
                            {"type": memory.memory_type, "text": memory.text}
                            for memory in memories
                        ],
                        ensure_ascii=False,
                    ),
                )
            except (
                hindsight_service.HindsightServiceError,
                RuntimeError,
                sqlite3.Error,
            ) as exc:
                show_cloud_error("Strategy generation", exc)
            else:
                st.session_state["latest_recommendation_id"] = recommendation_id
                st.session_state["latest_recommendation_client"] = str(selected["id"])
                st.success("Strategy generated from this client's isolated memory.")
                st.rerun()

    latest_id = st.session_state.get("latest_recommendation_id")
    if latest_id and st.session_state.get("latest_recommendation_client") == str(selected["id"]):
        recommendations = db.list_recommendations(str(selected["id"]))
        recommendation = next(
            (item for item in recommendations if item["id"] == latest_id), None
        )
        if recommendation:
            st.subheader("Recommended direction")
            st.markdown(recommendation["response"])
            st.caption("Grounded in Hindsight recall and reflect for this client.")
            if recommendation["recalled_memories"]:
                with st.expander("See memories used as context"):
                    for memory in json.loads(recommendation["recalled_memories"]):
                        st.markdown(f"**{memory['type']}** · {memory['text']}")


def copy_prompt_button(prompt: str, key: str) -> None:
    components.html(
        creative_strategy.copy_prompt_markup(prompt, key),
        height=48,
        scrolling=False,
    )


def render_creative_concept(
    concept: hindsight_service.CreativeConcept,
    index: int,
    recommendation_id: int,
) -> None:
    with st.container(border=True):
        st.markdown(f"### {index}. {concept.title}")
        details = st.columns(2)
        with details[0]:
            st.markdown("**Suggested background**")
            st.write(concept.suggested_background)
            st.markdown("**Colour palette**")
            st.write(concept.color_palette)
            st.markdown("**Visual style**")
            st.write(concept.visual_style)
        with details[1]:
            st.markdown("**Subject**")
            st.write(concept.subject)
            st.markdown("**Composition and layout**")
            st.write(concept.composition_layout)
            st.markdown("**Suggested headline**")
            st.write(concept.headline)
        st.markdown("**Image-generation prompt**")
        st.text_area(
            f"Prompt for concept {index}",
            value=concept.image_prompt,
            height=130,
            key=f"creative_prompt_{recommendation_id}_{index}",
            label_visibility="collapsed",
        )
        copy_prompt_button(
            concept.image_prompt, f"{recommendation_id}-{index}"
        )
        st.markdown("**How past learning influenced this concept**")
        st.write(concept.learning_explanation)


def render_saved_recommendation(recommendation: dict[str, object]) -> None:
    if recommendation["kind"] != "creative":
        st.markdown(str(recommendation["response"]))
        return
    try:
        creative_output = json.loads(str(recommendation["response"]))
        concepts = creative_strategy.parse_creative_output(creative_output)
    except (json.JSONDecodeError, ValueError):
        st.error("Could not display the saved creative concepts.")
        return
    for index, concept in enumerate(concepts, start=1):
        st.markdown(f"**{index}. {concept.title}** — {concept.headline}")


def render_creative_strategy_studio() -> None:
    page_header(
        "Creative Strategy Studio",
        "Turn client memory into visual direction.",
        "Plan a campaign look and create detailed, copy-ready image prompts. "
        "EchoPilot generates text only; it does not create image previews.",
    )
    if not clients:
        st.info("Create a client first in Client Management.")
        return

    selected = choose_client(clients, "Creative Studio client")
    st.markdown(
        f"**{selected['name']}** · {selected['brand_voice']}  \n"
        f"Audience: {selected['target_audience']}"
    )
    with st.form("creative_strategy_form", clear_on_submit=True):
        campaign_name = st.text_input("Upcoming campaign name *", max_chars=160)
        objective = st.text_area(
            "Campaign objective *", max_chars=800, height=85
        )
        platform = st.selectbox(
            "Platform",
            [
                "Instagram",
                "TikTok",
                "LinkedIn",
                "Facebook",
                "Pinterest",
                "YouTube",
                "Email / Web",
                "Other",
            ],
        )
        content_type = st.selectbox(
            "Type of content",
            [
                "Static post",
                "Carousel",
                "Short-form video cover",
                "Story",
                "Paid ad creative",
                "Website banner",
                "Other",
            ],
        )
        submitted = st.form_submit_button(
            "Recall client history and create concepts", type="primary"
        )

    if submitted:
        if not campaign_name.strip() or not objective.strip():
            st.error("Enter a campaign name and objective.")
        else:
            recall_query = creative_strategy.build_recall_query(
                str(selected["name"]),
                campaign_name.strip(),
                objective.strip(),
                platform,
                content_type,
            )
            try:
                memories = hindsight_service.recall_memories(
                    str(selected["bank_id"]), recall_query
                )
                context = creative_strategy.build_reflect_context(
                    selected,
                    campaign_name.strip(),
                    objective.strip(),
                    platform,
                    content_type,
                    memories,
                )
                reflect_query = (
                    f"Create exactly three distinct visual creative concepts for "
                    f"{campaign_name.strip()} for {selected['name']}. The objective "
                    f"is {objective.strip()}. The platform is {platform}; the content "
                    f"type is {content_type}. Follow this client's brand voice and "
                    "audience. Apply relevant recalled campaign observations and "
                    "marketer feedback. For each concept provide its suggested "
                    "background, colour palette, visual style, subject, composition "
                    "and layout, a short headline, a detailed image-generation "
                    "prompt, and a concise explanation of the past learning used. "
                    "If no relevant memories were recalled, base it on the profile "
                    "only and explicitly say previous campaign learning was unavailable."
                )
                concepts = hindsight_service.reflect_creative_concepts(
                    str(selected["bank_id"]), reflect_query, context
                )
                recommendation_id = db.add_recommendation(
                    client_id=str(selected["id"]),
                    kind="creative",
                    brief=creative_strategy.build_creative_brief(
                        campaign_name.strip(), objective.strip(), platform, content_type
                    ),
                    response=json.dumps(
                        {"concepts": [asdict(concept) for concept in concepts]},
                        ensure_ascii=False,
                    ),
                    recalled_memories=json.dumps(
                        [
                            {"type": memory.memory_type, "text": memory.text}
                            for memory in memories
                        ],
                        ensure_ascii=False,
                    ),
                )
                st.session_state["creative_latest_recommendation_id"] = recommendation_id
                st.session_state["creative_latest_client_id"] = str(selected["id"])
            except (
                hindsight_service.HindsightServiceError,
                RuntimeError,
                ValueError,
                sqlite3.Error,
            ) as exc:
                show_cloud_error("Creative strategy generation", exc)

    saved_creative = db.list_recommendations(
        str(selected["id"]), kind="creative"
    )
    if not saved_creative:
        st.info(
            "No creative strategies yet for this client. Add a campaign brief "
            "above to create three concepts."
        )
        return

    saved_by_id = {int(item["id"]): item for item in saved_creative}
    latest_id = st.session_state.get("creative_latest_recommendation_id")
    latest_client_id = st.session_state.get("creative_latest_client_id")
    default_index = 0
    if latest_client_id == str(selected["id"]) and latest_id in saved_by_id:
        default_index = list(saved_by_id).index(latest_id)
    selected_recommendation_id = st.selectbox(
        "Saved creative strategy",
        list(saved_by_id),
        index=default_index,
        format_func=lambda item_id: (
            f"{saved_by_id[item_id]['created_at']} · {saved_by_id[item_id]['brief']}"
        ),
    )
    recommendation = saved_by_id[selected_recommendation_id]
    try:
        concepts = creative_strategy.parse_creative_output(
            json.loads(str(recommendation["response"]))
        )
        recalled = json.loads(str(recommendation["recalled_memories"]))
    except (json.JSONDecodeError, ValueError):
        st.error("Could not load this saved creative strategy.")
        return

    if not recalled:
        st.info(
            "No relevant Hindsight memories were found. These concepts are based "
            "on the saved client profile, not previous campaign learning."
        )
    else:
        st.caption(
            f"Using {len(recalled)} memories recalled from {selected['name']}'s "
            "Hindsight bank, including any relevant campaign observations and feedback."
        )
        with st.expander("Inspect the recalled client memories"):
            for memory in recalled:
                st.markdown(f"**{memory['type']}** · {memory['text']}")

    st.subheader("Three visual concepts")
    for index, concept in enumerate(concepts, start=1):
        render_creative_concept(
            concept, index, int(recommendation["id"])
        )

    st.subheader("Give feedback on a concept")
    concept_by_title = {concept.title: concept for concept in concepts}
    with st.form(
        f"creative_feedback_form_{selected_recommendation_id}",
        clear_on_submit=True,
    ):
        selected_title = st.selectbox(
            "Creative concept",
            list(concept_by_title),
            key=f"creative_feedback_concept_{selected_recommendation_id}",
        )
        rating = st.radio(
            "How well does this concept fit the brief?",
            ["Useful", "Partly useful", "Not useful"],
            horizontal=True,
        )
        comments = st.text_area(
            "What should EchoPilot keep, change, or avoid?",
            max_chars=1500,
            height=90,
        )
        feedback_submitted = st.form_submit_button(
            "Save feedback and teach this client's memory"
        )
    if feedback_submitted:
        concept_feedback = (
            f"Creative concept '{selected_title}': "
            f"{comments.strip() or 'No additional written notes.'}"
        )
        try:
            feedback_id = db.add_feedback(
                client_id=str(selected["id"]),
                recommendation_id=int(recommendation["id"]),
                rating=rating,
                comments=concept_feedback,
            )
            feedback = next(
                item
                for item in db.list_feedback(str(selected["id"]))
                if item["id"] == feedback_id
            )
            retry_feedback_sync(feedback)
        except (sqlite3.Error, StopIteration):
            st.error(
                "Could not complete the creative feedback save. Check the "
                "Learning Loop before retrying."
            )


def render_memory_center() -> None:
    page_header(
        "Memory center",
        "Inspect what EchoPilot remembers.",
        "Search a single client's Hindsight bank and inspect the actual memories "
        "returned by Cloud.",
    )
    if not clients:
        st.info("Create a client first in Client Management.")
        return
    selected = choose_client(clients)
    st.caption(f"Memory bank: `{selected['bank_id']}`")
    with st.form("memory_recall_form"):
        query = st.text_input(
            "What do you want to recall?",
            placeholder="Which content approaches performed well?",
        )
        submitted = st.form_submit_button("Search this client's memories", type="primary")
    if submitted:
        if not query.strip():
            st.error("Enter a search question.")
        else:
            try:
                memories = hindsight_service.recall_memories(
                    str(selected["bank_id"]), query.strip()
                )
            except (
                hindsight_service.HindsightServiceError,
                RuntimeError,
            ) as exc:
                show_cloud_error("Memory recall", exc)
            else:
                st.session_state["memory_results"] = [
                    {"type": item.memory_type, "text": item.text} for item in memories
                ]
                st.session_state["memory_results_client"] = str(selected["id"])

    results = st.session_state.get("memory_results")
    if results is not None and st.session_state.get("memory_results_client") == str(selected["id"]):
        if not results:
            st.info("Hindsight returned no matching memories for that query.")
        else:
            st.markdown(f"**{len(results)} memories returned**")
            for index, memory in enumerate(results, start=1):
                with st.container(border=True):
                    st.caption(f"{index} · {memory['type']}")
                    st.write(memory["text"])


def render_feedback() -> None:
    page_header(
        "Learning loop",
        "Turn marketer judgment into memory.",
        "Feedback is saved locally and retained in the same client's Hindsight "
        "bank so future strategies can learn from it.",
    )
    if not clients:
        st.info("Create a client first in Client Management.")
        return
    selected = choose_client(clients)
    recommendations = db.list_recommendations(str(selected["id"]))
    if not recommendations:
        st.info("Generate a strategy for this client before adding feedback.")
        return

    recommendations_by_id = {item["id"]: item for item in recommendations}
    recommendation_id = st.selectbox(
        "Strategy",
        list(recommendations_by_id),
        format_func=lambda item_id: (
            f"{recommendations_by_id[item_id]['created_at']} · "
            f"{recommendations_by_id[item_id]['brief'][:90]}"
        ),
    )
    recommendation = recommendations_by_id[recommendation_id]
    with st.expander("Review the selected recommendation"):
        render_saved_recommendation(recommendation)

    selected_concept = None
    if recommendation["kind"] == "creative":
        try:
            concepts = creative_strategy.parse_creative_output(
                json.loads(str(recommendation["response"]))
            )
        except (json.JSONDecodeError, ValueError):
            st.error("Could not load this creative recommendation.")
            return
        concept_by_title = {concept.title: concept for concept in concepts}
        selected_concept = st.selectbox(
            "Creative concept to review",
            list(concept_by_title),
            key=f"learning_concept_{recommendation_id}",
        )
    with st.form("feedback_form", clear_on_submit=True):
        rating = st.radio(
            "How useful was this strategy?",
            ["Useful", "Partly useful", "Not useful"],
            horizontal=True,
        )
        comments = st.text_area(
            "What should EchoPilot remember for next time?",
            max_chars=1500,
            height=100,
            placeholder="Mention what to repeat, change, or avoid.",
        )
        submitted = st.form_submit_button("Save feedback and teach memory", type="primary")

    if submitted:
        feedback_comments = comments.strip()
        if selected_concept:
            feedback_comments = (
                f"Creative concept '{selected_concept}': "
                f"{feedback_comments or 'No additional written notes.'}"
            )
        try:
            feedback_id = db.add_feedback(
                client_id=str(selected["id"]),
                recommendation_id=int(recommendation["id"]),
                rating=rating,
                comments=feedback_comments,
            )
            feedback_item = next(
                item
                for item in db.list_feedback(str(selected["id"]))
                if item["id"] == feedback_id
            )
            retry_feedback_sync(feedback_item)
        except (sqlite3.Error, StopIteration):
            st.error(
                "Could not complete the feedback save. Check the Learning Loop "
                "before retrying."
            )

    st.subheader("Recent feedback")
    for item in db.list_feedback(str(selected["id"])):
        with st.expander(f"{item['created_at']} · {item['rating']}"):
            if item["comments"]:
                st.write(item["comments"])
            else:
                st.caption("No additional note.")
            if item["memory_synced"]:
                st.markdown('<span class="status-pill">Memory synced</span>', unsafe_allow_html=True)
            else:
                st.warning("Saved in SQLite; Hindsight memory sync is pending.")
                if st.button("Retry memory sync", key=f"retry_feedback_{item['id']}"):
                    retry_feedback_sync(item)
                    st.rerun()


PAGES = {
    "Dashboard": render_dashboard,
    "Client Management": render_client_management,
    "Campaign History": render_campaign_history,
    "AI Content Strategy Agent": render_strategy_agent,
    "Creative Strategy Studio": render_creative_strategy_studio,
    "Hindsight Memory Center": render_memory_center,
    "Feedback and Learning": render_feedback,
}

try:
    PAGES[section]()
except sqlite3.Error:
    st.error("Could not load this section from the local database.")
