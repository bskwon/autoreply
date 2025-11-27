import pandas as pd
import streamlit as st
import plotly.express as px
from pathlib import Path


BASE_DIR = Path(__file__).parent
RESPONSES_PATH = BASE_DIR / "email_responses.csv"

KEYWORDS = ["공동", "위탁", "연구수당", "혁신법"]


@st.cache_data
def load_responses() -> pd.DataFrame:
    """email_responses.csv를 로드하고, 키워드 리스트 컬럼을 추가합니다."""
    if not RESPONSES_PATH.exists():
        return pd.DataFrame()
    df = pd.read_csv(RESPONSES_PATH)
    # detected_keywords 문자열 -> 리스트 컬럼
    df["detected_keywords_list"] = df.get("detected_keywords", "").fillna("").apply(
        lambda x: [kw for kw in str(x).split(",") if kw]
    )
    return df


def save_response_update(
    email_id: int,
    final_reply: str,
    status: str,
) -> None:
    """선택한 이메일의 final_reply, status, replied_at을 업데이트합니다."""
    if not RESPONSES_PATH.exists():
        st.error("email_responses.csv 파일이 존재하지 않습니다.")
        return

    df = pd.read_csv(RESPONSES_PATH)
    if "email_id" not in df.columns:
        st.error("email_responses.csv 형식이 올바르지 않습니다 (email_id 없음).")
        return

    if email_id not in df["email_id"].tolist():
        st.error(f"email_id={email_id} 행을 찾을 수 없습니다.")
        return

    import datetime as _dt

    idx = df.index[df["email_id"] == email_id][0]
    df.at[idx, "final_reply"] = final_reply
    df.at[idx, "status"] = status

    if status == "sent":
        # 발송 완료 시점 업데이트
        df.at[idx, "replied_at"] = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    df.to_csv(RESPONSES_PATH, index=False, encoding="utf-8-sig")
    # 캐시 무효화
    load_responses.clear()


def build_keyword_stats(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["keyword", "count"])

    rows = []
    for kws in df["detected_keywords_list"]:
        for kw in kws:
            rows.append(kw)
    if not rows:
        return pd.DataFrame(columns=["keyword", "count"])

    s = pd.Series(rows).value_counts()
    return pd.DataFrame({"keyword": s.index, "count": s.values})


def main():
    st.set_page_config(
        page_title="이메일 자동답변 대시보드",
        page_icon="📧",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.title("📧 공공기관 이메일 자동 답변 대시보드")
    st.markdown(
        "가상의 민원/문의 메일에 대해 **키워드 기반 자동 답변** 결과를 한눈에 확인할 수 있는 화면입니다."
    )

    df = load_responses()
    if df.empty:
        st.warning(
            "표시할 데이터가 없습니다. 먼저 터미널에서 `python email_auto_reply.py` 를 실행해 "
            "`email_responses.csv` 를 생성해 주세요."
        )
        return

    # 사이드바 필터
    st.sidebar.header("필터")
    status_options = sorted(df["status"].dropna().unique().tolist())
    selected_status = st.sidebar.multiselect(
        "상태 선택", options=status_options, default=status_options
    )

    # 키워드 필터
    keyword_stats = build_keyword_stats(df)
    selected_keywords = st.sidebar.multiselect(
        "키워드 선택 (하나라도 포함)",
        options=KEYWORDS,
        default=KEYWORDS,
    )

    # 필터 적용
    filtered = df.copy()
    if selected_status:
        filtered = filtered[filtered["status"].isin(selected_status)]

    if selected_keywords:
        filtered = filtered[
            filtered["detected_keywords_list"].apply(
                lambda kws: any(kw in kws for kw in selected_keywords)
            )
        ]

    # 상단 요약 지표
    col1, col2, col3, col4 = st.columns(4)
    total_cnt = len(df)
    filtered_cnt = len(filtered)
    keyword_cnt = (df["detected_keywords_list"].apply(len) > 0).sum()
    sent_cnt = (df["status"] == "sent").sum()

    col1.metric("전체 이메일 수", f"{total_cnt}건")
    col2.metric("필터 적용 후 이메일 수", f"{filtered_cnt}건")
    col3.metric("키워드 포함 메일 수", f"{keyword_cnt}건")
    col4.metric("발송 완료(snt) 수", f"{sent_cnt}건")

    st.markdown("---")

    # 키워드 통계 차트
    st.subheader("키워드별 문의 건수")
    if not keyword_stats.empty:
        fig = px.bar(
            keyword_stats,
            x="keyword",
            y="count",
            text="count",
            color="keyword",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig.update_layout(
            xaxis_title="키워드",
            yaxis_title="문의 건수",
            showlegend=False,
            height=350,
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("키워드가 탐지된 메일이 아직 없습니다.")

    st.markdown("---")

    # 탭: 목록 / 상세
    tab1, tab2 = st.tabs(["📋 이메일 목록", "🔍 이메일 상세 보기"])

    with tab1:
        st.subheader("이메일 목록 (필터 적용)")
        display_cols = [
            "email_id",
            "sender",
            "subject",
            "received_at",
            "detected_keywords",
            "status",
        ]
        st.dataframe(
            filtered[display_cols].sort_values("email_id"),
            use_container_width=True,
            height=500,
        )

    with tab2:
        st.subheader("이메일 상세 및 답변 확인 / 승인·발송 처리")
        ids = filtered["email_id"].sort_values().tolist()
        if not ids:
            st.info("필터 조건에 해당하는 이메일이 없습니다.")
            return

        selected_id = st.selectbox("이메일 선택 (email_id)", options=ids)
        row = filtered[filtered["email_id"] == selected_id].iloc[0]

        st.markdown("#### 기본 정보")
        info_col1, info_col2 = st.columns(2)
        with info_col1:
            st.write(f"**발신자**: {row['sender']}")
            st.write(f"**수신일시**: {row['received_at']}")
        with info_col2:
            st.write(f"**상태**: {row['status']}")
            st.write(f"**회신일시**: {row.get('replied_at', '')}")

        st.markdown("#### 제목")
        st.write(row["subject"])

        st.markdown("#### 본문")
        st.write(row["body"])

        st.markdown("#### 탐지된 키워드")
        kws = row["detected_keywords_list"]
        if kws:
            st.write(", ".join(kws))
        else:
            st.write("탐지된 키워드 없음")

        st.markdown("#### 자동 생성된 답변 초안 (draft_reply)")
        st.text_area(
            label="자동 답변 초안",
            value=row.get("draft_reply", ""),
            height=200,
            disabled=True,
        )

        st.markdown("#### 최종 답변 작성 및 상태 변경 (워크플로우)")

        # final_reply 입력값: 기존 final_reply가 있으면 그것을, 없으면 draft_reply를 기본값으로 사용
        default_final = row.get("final_reply", "") or row.get("draft_reply", "")
        new_final_reply = st.text_area(
            label="최종 답변(final_reply) 편집",
            value=default_final,
            height=260,
        )

        current_status = row["status"]
        status_options = ["draft", "approved", "sent"]
        new_status = st.selectbox(
            "답변 상태(status)",
            options=status_options,
            index=status_options.index(current_status) if current_status in status_options else 0,
            help="draft: 작성 중 / approved: 검토 완료 / sent: 발송 완료",
        )

        col_save1, col_save2 = st.columns(2)
        with col_save1:
            if st.button("✅ 변경 내용 저장", type="primary"):
                save_response_update(
                    email_id=int(row["email_id"]),
                    final_reply=new_final_reply,
                    status=new_status,
                )
                st.success("변경 내용이 email_responses.csv에 저장되었습니다. 상단 필터를 다시 조정하면 새 데이터가 반영됩니다.")
        with col_save2:
            if st.button("📤 최종 답변 발송 처리 (sent로 변경)"):
                save_response_update(
                    email_id=int(row["email_id"]),
                    final_reply=new_final_reply,
                    status="sent",
                )
                st.success("해당 이메일이 sent 상태로 표시되었고, replied_at이 업데이트되었습니다.")


if __name__ == "__main__":
    main()


