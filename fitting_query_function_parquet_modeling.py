import os
import warnings
import sys

sys.path.append(os.getcwd())

warnings.filterwarnings(action='ignore')

import pandas as pd
import numpy as np
import time

import psycopg2
from sqlalchemy import create_engine
import datetime
import inspect
from tqdm import tqdm

try:
    from pulse_postgres_engine import engine_navicat_dev_postgresql, navicat_dev_postgresql_url, \
        engine_navicat_ops_postgresql, navicat_ops_postgresql_url
except:
    from py.pulse_postgres_engine import engine_navicat_dev_postgresql, navicat_dev_postgresql_url, \
        engine_navicat_ops_postgresql


def excute_query(raw_query, connection_url):
    # PostgreSQL 연결 정보
    connection = psycopg2.connect(connection_url)
    cursor = connection.cursor()

    # raw query 실행
    cursor.execute(raw_query)
    connection.commit()

    # PostgreSQL 연결 닫기
    cursor.close()
    connection.close()
    print('sql_excuted!')




import warnings

warnings.filterwarnings(action='ignore')

import pandas as pd
import numpy as np
import time

import psycopg2
from sqlalchemy import create_engine

import datetime



def create_antock_frame(db_connection, frame_name,fitting_date):
    cur = db_connection.cursor()

    query = f"""
    Drop table if exists pulse.{frame_name};
    CREATE TABLE pulse.{frame_name} as
    SELECT
        row_number() over(ORDER BY id_seq) as seq
        ,*
    FROM
        (
        SELECT
            id_seq
            ,enr
            ,crn
            ,'{fitting_date}'::date as base_ym
            ,extract(year from '{fitting_date}'::date) as base_y
            ,extract(month from '{fitting_date}'::date) as base_m
            ,'unv_company' as category
            ,null as default_tf
        FROM
            unv_company
        ) a;
    """

    cur.execute(query)
    db_connection.commit()

    cur.close()


def create_antock_nps(db_connection, frame_name, nps_name):
    cur = db_connection.cursor()

    query = f"""
    Drop table if exists pulse.{nps_name};
    CREATE TABLE pulse.{nps_name} AS

    SELECT t0.id_seq
    , year
    , month
    , salary
    , employee_cnt emp_cnt
    , joined_cnt
    , retired_cnt
    , effective_date nps_join_date
    , CONCAT(year, '-', month, '-01')::DATE ymd
    , DATE_PART('YEAR', effective_date) nps_join_y
    , DATE_PART('MONTH', effective_date) nps_join_m
    FROM unv_manpower t0
    WHERE t0.id_seq IN (SELECT DISTINCT id_seq FROM pulse.{frame_name});
    """

    cur.execute(query)
    db_connection.commit()

    cur.close()

def unv_company_introduction(db_connection, frame_name,store_dir):
    cur = db_connection.cursor()

    query = f"""
    WITH growth_up AS(
    SELECT t1.id_seq
    , COUNT(*) key_cnt
    FROM keyword.keyword_result t1, keyword.keyword_category t2
    WHERE t1.keyword = t2.sub_name AND t1.id_seq IN (SELECT DISTINCT id_seq FROM pulse.{frame_name})
    GROUP BY t1.id_seq
    )

    , nts_wtx AS (SELECT t0.id_seq,base_ym, year_of_publication
                                                , MIN(due_date) AS due_date
                                                , SUM(total_payment) AS total_payment
                                                , SUM(total_cnt) AS total_cnt
                                    FROM (SELECT id_seq, year_of_publication
                                                            , MIN(due_date) AS due_date 
                                                            , MAX(total_payment) AS total_payment
                                                            , MAX(SUBSTRING(arrears FROM '총\s*(\d+)\s*건')::INT) AS total_cnt
                                                FROM unv_wtx
                                                GROUP BY id_seq, year_of_publication

                                                UNION ALL

                                                SELECT id_seq, year_of_publication
                                                            , MIN(due_date) AS due_date
                                                            , MAX(ROUND(total_payment/1000, 0)) AS total_payment
                                                            , MAX(SUBSTRING(arrears FROM '총\s*(\d+)\s*건')::INT) AS total_cnt
                                                FROM unv_nts
                                                GROUP BY id_seq, year_of_publication
                                                ORDER BY id_seq
                                                ) t0 -- unv_nts, unv_wtx (id_seq, 연도별로 가장 작은 due_date, 가장 큰 체납액, 가장 큰 체납 횟수) 만든 후 union 
                                    INNER JOIN pulse.{frame_name} t1 ON t1.id_seq = t0.id_seq AND t0.due_date <= t1.base_ym
                                    GROUP BY t0.id_seq, year_of_publication,base_ym
                                    ORDER BY t0.id_seq) -- id_seq, 공개년도별 nts_wtx를 합친 후 가장 작은 due_date, 가장 큰 체납액, 가장 큰 체납 횟수


    , nts_wtx_cum AS(SELECT id_seq,base_ym, year_of_publication
                                            , MAX(year_of_publication) OVER (PARTITION BY id_seq,base_ym) AS max_year_of_publication
                                            , SUM(total_cnt) OVER (PARTITION BY id_seq,base_ym ORDER BY year_of_publication) AS total_cnt
                                            , SUM(total_payment) OVER (PARTITION BY id_seq,base_ym ORDER BY year_of_publication) AS total_payment
                                    FROM nts_wtx)


    , nts AS (SELECT t0.id_seq,base_ym, year_of_publication
                                    , MIN(due_date) AS due_date
                                    , MAX(ROUND(total_payment/1000, 0)) AS total_payment
                                    , MAX(SUBSTRING(arrears FROM '총\s*(\d+)\s*건')::INT) AS total_cnt
                        FROM unv_nts t0
                        INNER JOIN pulse.{frame_name} t1 ON t1.id_seq = t0.id_seq AND t0.due_date <= t1.base_ym
                        GROUP BY t0.id_seq, year_of_publication,base_ym
                        ORDER BY t0.id_seq)

    , nts_cum AS (SELECT id_seq,base_ym, year_of_publication
                                            , MIN(due_date) OVER (PARTITION BY id_seq,base_ym) AS min_due_date
                                            , MAX(year_of_publication) OVER (PARTITION BY id_seq,base_ym) AS max_year_of_publication
                                            , SUM(total_cnt) OVER (PARTITION BY id_seq,base_ym ORDER BY year_of_publication) AS total_cnt
                                            , SUM(total_payment) OVER (PARTITION BY id_seq,base_ym ORDER BY year_of_publication) AS total_payment
                                FROM nts)


    , wtx AS (SELECT t0.id_seq,base_ym, year_of_publication
                                    , MIN(due_date) AS due_date
                                    , MAX(total_payment) AS total_payment
                                    , MAX(SUBSTRING(arrears FROM '총\s*(\d+)\s*건')::INT) AS total_cnt
                        FROM unv_wtx t0
                        INNER JOIN pulse.{frame_name} t1 ON t1.id_seq = t0.id_seq AND t0.due_date <= t1.base_ym
                        GROUP BY t0.id_seq, year_of_publication,base_ym
                        ORDER BY t0.id_seq)

    , wtx_cum AS (SELECT id_seq,base_ym, year_of_publication
                                            , MIN(due_date) OVER (PARTITION BY id_seq,base_ym) AS min_due_date
                                            , MAX(year_of_publication) OVER (PARTITION BY id_seq,base_ym) AS max_year_of_publication
                                            , SUM(total_cnt) OVER (PARTITION BY id_seq,base_ym ORDER BY year_of_publication) AS total_cnt
                                            , SUM(total_payment) OVER (PARTITION BY id_seq,base_ym ORDER BY year_of_publication) AS total_payment
                                FROM wtx)

    , molit_base as(
       select distinct on (t1.id_seq,t1.base_ym) t1.id_seq,t1.base_ym,t1.base_y,t2.pnu FROM
       pulse.{frame_name} t1
       left join unv_company t2
       on t1.id_seq = t2.id_seq)

    , molit as(
     select t1.id_seq,t1.base_ym,t1.pnu, t2.pblntf_pclnd,month,
		 min(month) over (partition by t1.id_seq,t1.base_ym) as min_month from 
     molit_base t1
     left join unv_molit t2
     on t1.pnu = t2.pnu and t2.pblntf_de >= TO_DATE(t1.base_y -1 || '-' || 1 || '-' || 1, 'YYYY-MM-DD')
     and t2.pblntf_de <=  TO_DATE(t1.base_y -1 || '-' || 12 || '-' || 31, 'YYYY-MM-DD')
    )
    , nm_addr_chng_base as (
        select a.*, substr(a.pnu,1,10) as pnu_n, 
        coalesce(lag(a.history_create_date) over (partition by a.id_seq order by history_create_date), b.est_date)
        as history_date 
        from 
        (
        select a1.id_seq, a1.company_name, a1.pnu, now()::date as history_create_date from identified.identified a1
        where a1.id_seq in (select distinct id_seq from pulse.{frame_name})
        union all 
        select a2.id_seq, a2.company_name, a2.pnu, a2.history_create_date from identified.identified_history a2
        where a2.id_seq in (select distinct id_seq from pulse.{frame_name}) ) a, unv_company b
        where a.id_seq = b.id_seq
        )
        , nm_addr_chng as (
        select t0.id_seq,t1.base_ym, count(distinct company_name) as nm_chng_cnt,count(distinct pnu_n) as addr_chng_cnt 
        from nm_addr_chng_base t0, pulse.{frame_name} t1 
        where t0.id_seq = t1.id_seq and 
        t0.history_date <= greatest(t1.base_ym::date, '2023-04-07'::date)
        group by t0.id_seq, t1.base_ym
        )
        
    , rst AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.default_tf
    , t0.base_ym
    , CASE WHEN (t1.nm_chng_cnt > 1) THEN 1
                 ELSE 0
                 END nm_chng_tf
    , CASE WHEN (t2.key_cnt >= 1) THEN 1
                 ELSE 0
                 END growth_up_tf
    ,CASE WHEN (t1.addr_chng_cnt > 1) THEN 1
			 ELSE 0
			 END address_chng_tf
    , array_length(regexp_split_to_array(t5.ceo_name, '[/\|]'), 1) ceo_name_cnt
    , pulse.date_diff_month(t0.base_ym, est_date) bsn_opr_month
    , LEFT(t5.ksic_code, 1) ksic_code
    , t5.corporate_type
    , (t6.homepage_url IS NOT NULL)::INT homepage_tf
    , (t5.email IS NOT NULL)::INT email_tf
    , CASE WHEN t5.email IS NULL THEN NULL
                 WHEN (t5.email IS NOT NULL AND SPLIT_PART(t5.email,'@',2) NOT IN ('naver.com', 'gmail.com', 'hanmail.net', 'daum.net', 'nate.com', 'paran.com', 'korea.com', 'hotmail.com', 'yahoo.com', 'yahoo.co.kr', 'empal.com', 'dreamwiz.com', 'unitel.co.kr', 'lycos.co.kr', 'hanafos.com', 'hitel.net'))	THEN 0
                 ELSE 1
        END domain_tf
    , t8.pblntf_pclnd
    , CASE WHEN t7.total_cnt > 0 THEN 1 ELSE 0 END nts_wtx_tf -- 국세+지방세 체납여부 (당해)
    , COALESCE(t7.total_cnt, 0) AS nts_wtx_cnt -- 국세+지방세 체납횟수 (당해)
    , COALESCE(t7.total_payment, 0) AS nts_wtx_amt -- 국세+지방세 체납금액 (당해)
    , CEIL((t7.total_payment::numeric / NULLIF(t7.total_cnt, 0))) AS nts_wtx_avg_amt -- 국세+지방세 체납금액 / 국세+지방세 체납 횟수 (당해)

    , CASE WHEN t7_1.total_cnt > 0 THEN 1 ELSE 0 END nts_wtx_cum_tf -- 국세+지방세 체납여부 (누적)
    , COALESCE(t7_1.total_cnt, 0) AS nts_wtx_cum_cnt -- 국세+지방세 체납횟수 (누적)
    , COALESCE(t7_1.total_payment, 0) AS nts_wtx_cum_amt -- 국세+지방세 체납금액 (누적)
    , CEIL((t7_1.total_payment::numeric / NULLIF(t7_1.total_cnt, 0))) AS nts_wtx_cum_avg_amt -- 국세+지방세 체납금액 / 국세+지방세 체납 횟수 (누적)


    , CASE WHEN t10.total_cnt > 0 THEN 1 ELSE 0 END nts_tf -- 국세 체납 여부 (당해)
    , COALESCE(t10.total_cnt, 0) AS nts_cnt -- 국세 체납 횟수 (당해)
    , COALESCE(t10.total_payment, 0) AS nts_amt -- 국세 체납 금액 (당해)
    , CEIL((t10.total_payment::numeric / NULLIF(t10.total_cnt, 0))) AS nts_avg_amt -- 국세 체납 금액 / 국세 체납 횟수 (당해)

    , CASE WHEN t10_1.total_cnt > 0 THEN 1 ELSE 0 END nts_cum_tf -- 국세 체납 여부 (누적)
    , COALESCE(t10_1.total_cnt, 0) AS nts_cum_cnt -- 국세 체납 횟수 (누적)
    , COALESCE(t10_1.total_payment, 0) AS nts_cum_amt -- 국세 체납 금액 (누적)
    , CEIL((t10_1.total_payment::numeric / NULLIF(t10_1.total_cnt, 0))) AS nts_cum_avg_amt -- 국세 체납 금액 / 국세 체납 횟수 (누적)
    , pulse.date_diff_month(t0.base_ym, t10_1.min_due_date::DATE) AS nts_first_due_opr_month -- 국세 체납 최초 납기일자와 평가일 간 거리 (누적)
    , (t0.base_y - t10_1.max_year_of_publication) * 12 AS nts_last_pub_opr_month -- 국세 체납 마지막 공개일자와 평가일 간 거리 (누적)



    , CASE WHEN t11.total_cnt > 0 THEN 1 ELSE 0 END wtx_tf -- 국세 체납 여부 (당해)
    , COALESCE(t11.total_cnt, 0) AS wtx_cnt -- 지방세 체납 횟수 (당해)
    , COALESCE(t11.total_payment, 0) AS wtx_amt -- 지방세 체납 금액 (당해)
    , CEIL((t11.total_payment::numeric / NULLIF(t11.total_cnt, 0))) AS wtx_avg_amt -- 지방세 체납 금액 / 지방세 체납 횟수 (당해)

    , CASE WHEN t11_1.total_cnt > 0 THEN 1 ELSE 0 END wtx_cum_tf -- 지방세 체납 여부 (누적)
    , COALESCE(t11_1.total_cnt, 0) AS wtx_cum_cnt -- 지방세 체납 횟수 (누적)
    , COALESCE(t11_1.total_payment, 0) AS wtx_cum_amt -- 지방세 체납 금액 (누적)
    , CEIL((t11_1.total_payment::numeric / NULLIF(t11_1.total_cnt, 0))) AS wtx_cum_avg_amt -- 지방세 체납 금액 / 지방세 체납 횟수 (누적)
    , pulse.date_diff_month(t0.base_ym, t11_1.min_due_date::DATE) AS wtx_first_due_opr_month -- 지방세 체납 최초 납기일자와 평가일 간 거리
    , (t0.base_y - t11_1.max_year_of_publication) * 12 AS wtx_last_pub_opr_month -- 국세 체납 마지막 공개일자와 평가일 간 거리 (누적)

    , SPLIT_PART(t5.address, ' ', 1) address1
    , SPLIT_PART(t5.address, ' ', 2) address2
    , t9.bsn_history_cnt
    , (t5.company_information IS NOT NULL)::INT company_info_tf
    , t5.market market_type
    , t5.corporate_status
    , (t5.termination = 'CLOSED' AND t5.termination_date <= t0.base_ym)::INT termination_closed_tf
    , t12.officer_cnt
    , (t13.contribution_cnt > 0)::INT last_quarter_contribution_tf
    , t13.contribution_cnt last_quarter_contribution_cnt
    , regexp_replace(t13.last_quarter_contribution_type, E'[\\n\\r]+', ',', 'g' ) as last_quarter_contribution_type
    , t13.last_quarter_contribution_amt

    FROM pulse.{frame_name} t0
    LEFT JOIN nm_addr_chng t1 ON t0.id_seq = t1.id_seq and t0.base_ym = t1.base_ym
    LEFT JOIN growth_up t2 ON t0.id_seq = t2.id_seq
    LEFT JOIN unv_company t5 ON t0.id_seq = t5.id_seq
    LEFT JOIN unv_homepage_info t6 ON t0.id_seq = t6.id_seq
    LEFT JOIN (select distinct on (id_seq,base_ym) * from molit where month = min_month) t8 ON t0.id_seq = t8.id_seq and t0.base_ym = t8.base_ym
    LEFT JOIN (SELECT id_seq, COUNT(DISTINCT history) bsn_history_cnt FROM unv_new_history GROUP BY id_seq) t9 ON t0.id_seq = t9.id_seq
    LEFT JOIN (SELECT id_seq, year, COUNT(DISTINCT name) officer_cnt FROM unv_dart_executives GROUP BY id_seq, year) t12 ON t0.id_seq = t12.id_seq AND t0.base_y = t12.year
    LEFT JOIN (SELECT id_seq, year, COUNT(DISTINCT inv_prm) contribution_cnt, STRING_AGG(DISTINCT invstmnt_purps, ',') last_quarter_contribution_type, SUM(DISTINCT frst_acqs_amount) last_quarter_contribution_amt FROM unv_dart_other_corp_invest GROUP BY id_seq, year) t13 ON t0.id_seq = t13.id_seq AND t0.base_y = t13.year 
    LEFT JOIN nts_wtx t7 ON t0.id_seq = t7.id_seq AND t7.year_of_publication = (t0.base_y::int) and t7.base_ym = t0.base_ym
    LEFT JOIN (SELECT * FROM nts_wtx_cum WHERE year_of_publication = max_year_of_publication) t7_1 ON t0.id_seq = t7_1.id_seq and t0.base_ym = t7_1.base_ym
    LEFT JOIN nts t10 ON t0.id_seq = t10.id_seq AND t10.year_of_publication = (t0.base_y::int) and t10.base_ym = t0.base_ym
    LEFT JOIN (SELECT * FROM nts_cum WHERE year_of_publication = max_year_of_publication) t10_1 ON t0.id_seq = t10_1.id_seq  and t0.base_ym = t10_1.base_ym
    LEFT JOIN wtx t11 ON t0.id_seq = t11.id_seq AND t11.year_of_publication = (t0.base_y::int) and t11.base_ym = t0.base_ym
    LEFT JOIN (SELECT * FROM wtx_cum WHERE year_of_publication = max_year_of_publication) t11_1 ON t0.id_seq = t11_1.id_seq  and t0.base_ym = t11_1.base_ym




    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t0.nm_chng_tf
    , t0.growth_up_tf
    , t0.address_chng_tf
    , t0.ceo_name_cnt
    , CASE WHEN t0.bsn_opr_month <0 THEN 0
           ELSE t0.bsn_opr_month
      END bsn_opr_month
    , t0.ksic_code
    , t0.corporate_type
    , t0.homepage_tf
    , t0.email_tf
    , t0.domain_tf portal_domain_tf
    , t0.pblntf_pclnd
    , (t0.pblntf_pclnd > AVG(t0.pblntf_pclnd) OVER ())::INT pblntf_pclnd_avg_tf
    , nts_wtx_tf
    , nts_wtx_cnt
    , nts_wtx_amt
    , nts_wtx_avg_amt
    , nts_wtx_cum_tf
    , nts_wtx_cum_cnt
    , nts_wtx_cum_amt
    , nts_wtx_cum_avg_amt
    , nts_tf
    , nts_cnt
    , nts_amt
    , nts_avg_amt
    , nts_cum_tf
    , nts_cum_cnt 
    , nts_cum_amt
    , nts_cum_avg_amt
    , nts_first_due_opr_month
    , nts_last_pub_opr_month
    , wtx_tf
    , wtx_cnt
    , wtx_amt
    , wtx_avg_amt
    , wtx_cum_tf
    , wtx_cum_cnt
    , wtx_cum_amt
    , wtx_cum_avg_amt
    , wtx_first_due_opr_month
    , wtx_last_pub_opr_month
    , t0.address1
    , t0.address2
    , COALESCE(t0.bsn_history_cnt, 0) bsn_history_tf
    , (t0.bsn_opr_month > AVG(t0.bsn_opr_month) OVER ())::INT bsn_opr_month_avg_tf
    , t0.company_info_tf
    , t0.market_type
    , corporate_status
    , termination_closed_tf
    , officer_cnt
    , COALESCE(last_quarter_contribution_tf,0) last_quarter_contribution_tf 
    , COALESCE(last_quarter_contribution_cnt,0) last_quarter_contribution_cnt
    , last_quarter_contribution_type
    , COALESCE(last_quarter_contribution_amt,0) last_quarter_contribution_amt
    FROM rst t0
    WHERE id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_introduction.parquet'), index=False)


def unv_company_fn_part(db_connection, frame_name,store_dir):
    """
    finance_seq_tf 재무정보 존재 여부
    stand_date_opr_month -- 직전 결산월 대비 결산일까지 경과기간
    stand_date_opr_month_avg_tf -- 직전 결산월 대비 결산일까지 경과기간 평균초과 여부
    """
    cur = db_connection.cursor()

    query = f"""
    WITH t2 AS (
    SELECT id_seq
    , (year) "year"
    FROM unv_finance
    WHERE id_seq IN (SELECT DISTINCT id_seq FROM pulse.{frame_name} WHERE id_seq IS NOT NULL)
    )

    , rst AS(
    SELECT seq
    , t0.id_seq
    , t0.category
    , base_ym
    , default_tf
    , CASE WHEN t0.id_seq IS NULL THEN NULL ELSE (t2.year = date_part('year', t0.base_ym - '18 month'::interval))::INT END finance_seq_tf
    , CASE WHEN t2.year IS NOT NULL THEN date_part('year',t0.base_ym - '18 month'::interval) - t2.year ELSE NULL END stand_date_opr_month
		, t2.year
		, max(t2.year) over (partition by t0.id_seq, t0.base_ym) as max_year
    FROM pulse.{frame_name} t0 
    LEFT JOIN t2 ON t0.id_seq = t2.id_seq AND date_part('year', t0.base_ym - '18 month'::interval) >= t2.year
    WHERE t0.id_seq IS NOT NULL
    )

    SELECT seq
    , t0.id_seq
    , t0.category
    , base_ym
    , default_tf
		, finance_seq_tf
		, stand_date_opr_month
    , (t0.stand_date_opr_month > AVG(t0.stand_date_opr_month) OVER ())::INT stand_date_opr_month_avg_tf
    FROM rst t0
    WHERE id_seq IS NOT NULL and year = max_year ;


    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_fn_part.parquet'), index=False)


def unv_company_certification_modified(db_connection, frame_name,store_dir):
    cur = db_connection.cursor()

    query = f"""
        WITH inno AS (
        SELECT id_seq
        , MAX(cert_date) cert_date
        , MAX(cert_exp_date) cert_exp_date
        FROM unv_innobiz
        GROUP BY id_seq, target_document_id 
        )

        , inno_calc AS (
        SELECT DISTINCT base_ym, id_seq
        , COUNT(cert_date) OVER (PARTITION BY id_seq,  base_ym) inno_cert_date_cnt
        , MIN(cert_date) OVER (PARTITION BY id_seq,  base_ym) inno_cert_date
        , MAX(cert_exp_date) FILTER (WHERE cert_exp_date <= base_ym) OVER (PARTITION BY id_seq,  base_ym) inno_cert_exp_date 
        FROM (SELECT DISTINCT  base_ym, t0.id_seq, a.cert_date, a.cert_exp_date	
                                FROM pulse.{frame_name} t0 
                                LEFT JOIN inno a ON t0.id_seq = a.id_seq AND a.cert_date <= t0.base_ym) t0
        )

        , main AS (
        SELECT id_seq
        , MAX(cert_start_date) cert_start_date
        , MAX(cert_end_date) cert_end_date
        FROM unv_mainbiz
        GROUP BY id_seq, target_document_id
        )

        , main_calc AS (
        SELECT DISTINCT base_ym, id_seq
        , COUNT(cert_start_date) OVER (PARTITION BY id_seq,  base_ym) mainbiz_cert_date_cnt
        , MIN(cert_start_date) OVER (PARTITION BY id_seq,  base_ym) mainbiz_cert_date
        , MAX(cert_end_date) FILTER (WHERE cert_end_date <= base_ym) OVER (PARTITION BY id_seq,  base_ym) mainbiz_cert_exp_date 
        FROM (SELECT DISTINCT   base_ym, t0.id_seq, a.cert_start_date, a.cert_end_date
                                FROM pulse.{frame_name} t0 
                                LEFT JOIN main a ON t0.id_seq = a.id_seq AND a.cert_start_date <= t0.base_ym) a
        )

        , ven AS (
        SELECT DISTINCT id_seq, venture_cert_date, venture_cert_exp_date
        FROM unv_venture_detail
        )

        , ven_calc AS (
        SELECT DISTINCT base_ym, id_seq
        , COUNT(venture_cert_date) OVER (PARTITION BY id_seq,  base_ym) venture_cert_date_cnt
        , MIN(venture_cert_date) OVER (PARTITION BY id_seq,  base_ym) venture_cert_date
        , MAX(venture_cert_exp_date) FILTER (WHERE venture_cert_exp_date <= base_ym) OVER (PARTITION BY id_seq,  base_ym) venture_cert_exp_date
        FROM (SELECT DISTINCT  base_ym, t0.id_seq, a.venture_cert_date, a.venture_cert_exp_date
                                FROM pulse.{frame_name} t0 
                                LEFT JOIN ven a	ON t0.id_seq = a.id_seq AND venture_cert_date <= t0.base_ym) a
        )

        , comsale AS (
        SELECT  id_seq
        , ROW_NUMBER() OVER (PARTITION BY id_seq) rn
        , MIN(cert_date) comsale_cert_date
        , REGEXP_MATCHES(STRING_AGG(DISTINCT comsale_status, ',')::VARCHAR, '(통신판매업 신고|타시군구전입)') comsale_status
        FROM unv_comsale
        GROUP BY id_seq
        ORDER BY id_seq
        )
        , sbg AS (
        SELECT distinct t0.id_seq,t0.base_ym, 
        string_agg(t1.brand_name, ',') brand_name,
        count(t1.id_seq) as smallgiant_brand_cnt,
        max(t1.year) as sbg_max_year 
        FROM pulse.{frame_name} t0, unv_sbg t1
        where t0.id_seq = t1.id_seq and t0.base_ym >= TO_DATE(CONCAT(t1.year::int, '-', 05, '-', 01), 'YYYY-MM-DD')
        GROUP BY t0.id_seq,t0.base_ym

        )

        , ysbg AS (
        SELECT distinct t0.id_seq,t0.base_ym, 
        MIN(t1.year) as cert_year,
        count(t1.year) as sbg_year_cnt,
        max(t1.year) as ysbg_max_year 
        FROM pulse.{frame_name} t0, unv_ysbg t1
        where t0.id_seq = t1.id_seq and t0.base_ym >= TO_DATE(CONCAT(t1.year::int, '-', 01, '-', 01), 'YYYY-MM-DD')
        GROUP BY t0.id_seq,t0.base_ym
        )

        , resoven AS (
        SELECT id_seq
        , MAX(cert_date) cert_date
        , MAX(cert_exp_date) cert_exp_date
        FROM unv_resoven
        WHERE (date_part('year', cert_exp_date) - date_part('year', cert_date)) = 3
        GROUP BY id_seq, target_document_id
        )

        , resoven_calc AS (
        SELECT DISTINCT base_ym, id_seq
        , COUNT(cert_date) OVER (PARTITION BY id_seq,  base_ym) resoven_cert_date_cnt
        , MIN(cert_date) OVER (PARTITION BY id_seq,  base_ym) resoven_cert_date
        , MAX(cert_exp_date) FILTER (WHERE cert_exp_date <= base_ym) OVER (PARTITION BY id_seq,  base_ym) resoven_cert_exp_date
        FROM (SELECT DISTINCT  base_ym, t0.id_seq, a.cert_date, a.cert_exp_date	
                                FROM pulse.{frame_name} t0 
                                LEFT JOIN resoven a ON t0.id_seq = a.id_seq AND cert_date <= t0.base_ym) a
        )

        , research_1 AS (
        SELECT
                id_seq
                ,base_ym
                ,sum(lab_cnt) as lab_cnt
        FROM
                (
                SELECT t1.id_seq
                ,t2.base_ym
                , t1.research_initial_recognition_date
                , COUNT(distinct t1.research_lab_name) lab_cnt
                FROM unv_research_lab as t1,pulse.{frame_name} as t2
                WHERE t1.id_seq = t2.id_seq and t1.updated_datetime IS NOT NULL and (t2.base_ym <= t1.eviction_date or t1.eviction_date is null)
                and t2.base_ym >= t1.research_initial_recognition_date
                GROUP BY t1.id_seq,t2.base_ym, t1.research_initial_recognition_date

                ) a
        GROUP BY
                id_seq,base_ym
        )

        , research_2 AS (
        SELECT t1.id_seq
        , t2.base_ym
        , string_agg(DISTINCT t1.research_lab_type, ', ') FILTER (WHERE t1.research_lab_type IN ('연구소', '전담부서')) research_lab_type
        FROM unv_research_lab as t1,pulse.{frame_name} as t2
        WHERE t1.id_seq = t2.id_seq and t1.updated_datetime IS NOT NULL and (t2.base_ym <= t1.eviction_date or t1.eviction_date is null)
        and t2.base_ym >= t1.research_initial_recognition_date
        GROUP BY t1.id_seq,t2.base_ym

        )

        , lab_scale_tbl AS(
        SELECT distinct t1.id_seq
        , t2.base_ym
        , t1.research_lab_scale
        , CASE WHEN t1.research_lab_scale = '연구원창업' THEN 1
                                 WHEN t1.research_lab_scale = '소기업' THEN 2
                                 WHEN t1.research_lab_scale = '벤처기업' THEN 3
                                 WHEN t1.research_lab_scale = '중기업' THEN 4
                                 WHEN t1.research_lab_scale = '중견기업' THEN 5

                                 ELSE  6 
                END lab_scale
        FROM unv_research_lab as t1,pulse.{frame_name} as t2
        WHERE t1.id_seq = t2.id_seq and t1.updated_datetime IS NOT NULL and (t2.base_ym <= t1.eviction_date or t1.eviction_date is null)
        and t2.base_ym >= t1.research_initial_recognition_date

        )

        ,  adv_tech AS(
    	SELECT distinct
    		t0.id_seq,
    		t1.base_ym,
    		(sum((t0.adv_tech_part ~ '(제조|기기|부품|장비)' ) :: INT) >= 1)::int AS adv_tech_part_manu_tf,
    		(sum((t0.adv_tech_part ~ '(서비스|소프트웨어)' ) :: INT ) >= 1)::int AS adv_tech_part_service_tf 
    	FROM
    		unv_adv_tech_new as t0, pulse.{frame_name} as t1
    		where t0.id_seq = t1.id_seq and t0.adv_tech_date <= t1.base_ym
    		group by t0.id_seq,t1.base_ym 
        )

        , green_product AS(
        SELECT DISTINCT(id_seq)
        , 'green' AS product
        FROM unv_green_product_company
        )

        , nep AS(
        SELECT DISTINCT id_seq, nep_date, nep_exp_date
        FROM unv_nep
        )

        , nep_calc AS(
        SELECT DISTINCT base_ym, id_seq
        , ROW_NUMBER() OVER (PARTITION BY id_seq, base_ym) rn
        , COUNT(nep_date) OVER (PARTITION BY id_seq,  base_ym) nep_cnt 
        , MIN(nep_date) OVER (PARTITION BY id_seq,  base_ym) nep_cert_date
        , MAX(nep_exp_date) FILTER (WHERE nep_exp_date <= base_ym) OVER (PARTITION BY id_seq,  base_ym) nep_cert_exp_date
        FROM (SELECT DISTINCT  base_ym, t0.id_seq, a.nep_date, a.nep_exp_date 
                                FROM pulse.{frame_name} t0
                            LEFT JOIN nep a ON t0.id_seq = a.id_seq AND nep_date <= t0.base_ym) a
        )

        , net AS(
        SELECT DISTINCT id_seq
        , net_date
        , net_exp_date
        , net_scale
        FROM unv_net
        )

        , net_calc AS(
        SELECT DISTINCT base_ym, id_seq
        , ROW_NUMBER() OVER (PARTITION BY id_seq, base_ym) rn
        , COUNT(net_date) OVER (PARTITION BY id_seq,  base_ym) net_cnt
        , MIN(net_date) OVER (PARTITION BY id_seq,  base_ym) net_cert_date
        , MAX(net_exp_date) FILTER (WHERE net_exp_date <= base_ym) OVER (PARTITION BY id_seq,  base_ym) net_cert_exp_date
        , REGEXP_MATCHES(STRING_AGG(a.net_scale, ',') OVER (PARTITION BY id_seq,  base_ym), '(대기업)') conglomerate
        FROM (SELECT DISTINCT  base_ym, t0.id_seq, a.net_date, a.net_exp_date , a.net_scale
                                FROM pulse.{frame_name} t0
                            LEFT JOIN net a ON t0.id_seq = a.id_seq AND net_date <= t0.base_ym) a
        )
        , trade AS(
        SELECT distinct t0.id_seq,t0.base_ym,count(t1.customs_clearance_code) as trade_cnt from pulse.{frame_name} t0, unv_trade_new t1
        where t0.id_seq = t1.id_seq and t0.base_ym <= coalesce(t1.expired_date,t0.base_ym) 
        group by t0.seq,t0.id_seq,t0.base_ym
        )
        , haccp AS (
            SELECT distinct t0.id_seq,t0.base_ym, t0.default_tf
                            , COALESCE(COUNT(DISTINCT haccp_no), 0) AS haccp_cert_date_cnt -- haccp 인증 횟수
                            , MIN(cert_date)::DATE AS min_cert_date
                            , MAX(cert_exp_date)::DATE AS max_cert_exp_date
                            , COUNT(DISTINCT CASE WHEN cert_exp_date < (base_ym - INTERVAL '1 month') THEN haccp_no END) AS haccp_cert_exp_date_cnt -- 만료된 인증 개수

            FROM pulse.{frame_name} t0
            LEFT JOIN unv_haccp t1 ON t0.id_seq = t1.id_seq AND t1.cert_date <= t0.base_ym
            GROUP BY t0.id_seq, t0.base_ym, t0.default_tf   
        )
        , factory AS (
            SELECT distinct t0.id_seq,t0.base_ym
                            , min(pulse.date_diff_month(t0.base_ym, t1.initial_cert_date)) as factory_opr_month
                            , (count(t1.factory_num) != 0)::int as factory_tf

            FROM pulse.{frame_name} t0
            LEFT JOIN unv_factory_on t1 ON t0.id_seq = t1.id_seq AND t1.initial_cert_date <= t0.base_ym
            GROUP BY t0.id_seq, t0.base_ym   
        ) 
       
        , rst AS (
        SELECT t0.seq
        , t0.id_seq
        , t0.base_ym
        , t0.default_tf
        , (t1.inno_cert_date IS NOT NULL)::INT innobiz_cert_date_tf
        , t1.inno_cert_date_cnt innobiz_cert_date_cnt
        , (t1.inno_cert_exp_date IS NOT NULL)::INT innobiz_cert_exp_date_tf
        , (t2.mainbiz_cert_date IS NOT NULL)::INT mainbiz_cert_date_tf
        , t2.mainbiz_cert_date_cnt
        , (t2.mainbiz_cert_exp_date IS NOT NULL)::INT mainbiz_cert_exp_date_tf
        , (t3.venture_cert_date IS NOT NULL)::INT venture_cert_date_tf
        , t3.venture_cert_date_cnt
        , (t3.venture_cert_exp_date IS NOT NULL)::INT venture_cert_exp_date_tf
        , (t4.comsale_cert_date IS NOT NULL)::INT comsale_join_date_tf
        , ((t0.base_y * 12) + t0.base_m) - (DATE_PART('YEAR', t4.comsale_cert_date)*12 + DATE_PART('MONTH', t4.comsale_cert_date)) comsale_join_date_opr_month
        , (t5.smallgiant_brand_cnt IS NOT NULL)::INT smallgiant_brand_tf
        , t5.smallgiant_brand_cnt as smallgiant_brand_cnt
        , case when t5.sbg_max_year is null then null
        else floor(pulse.date_diff_month(t0.base_ym,TO_DATE(CONCAT(t5.sbg_max_year::int + 1, '-', 04, '-', 30), 'YYYY-MM-DD'))::numeric/12::numeric) + 1 end as smallgiant_brand_opr_month
        , (t6.cert_year IS NOT NULL)::INT sbg_year_tf
        , t6.sbg_year_cnt
        ,case when t6.ysbg_max_year is null then null 
        else floor(pulse.date_diff_month(t0.base_ym,TO_DATE(CONCAT(t6.ysbg_max_year::int + 1, '-', 01, '-', 01), 'YYYY-MM-DD'))::numeric/12) +1 end as sbg_year_opr_month 
        , (t7.trade_cnt IS NOT NULL)::INT trade_tf
        , (t8.resoven_cert_date IS NOT NULL)::INT resoven_cert_date_tf
        , (t9.cert_date IS NOT NULL)::INT soven_cert_date_tf
        , (t10.permission_date IS NOT NULL)::INT mois_permission_date_tf
        , CASE WHEN t14.lab_cnt > 0 THEN 1 
                                 ELSE 0 
                END research_lab_seq_tf
        , COALESCE(t14.lab_cnt, 0) lab_cnt
        , t23.research_lab_type
        , t15.avg_lab_scale
        , (t14.lab_cnt > AVG(t14.lab_cnt) OVER ())::INT lab_cnt_avg_tf
        , COALESCE(t16.adv_tech_part_manu_tf,0) as adv_tech_part_manu_tf
        , COALESCE(t16.adv_tech_part_service_tf,0) as adv_tech_part_service_tf
        , (t4.comsale_cert_date IS NOT NULL AND t4.comsale_status IS NOT NULL)::INT comsale_status
        , (t17.product IS NOT NULL)::INT green_product_tf
        , ((t0.base_y)*12 + t0.base_m) - (DATE_PART('YEAR', t1.inno_cert_exp_date)*12 + DATE_PART('MONTH', t1.inno_cert_exp_date)) innobiz_cert_end_date_opr_month
        , (t19.nep_cert_date IS NOT NULL)::INT nep_tf
        , t19.nep_cnt
        , ((t0.base_y)*12 + t0.base_m) - (DATE_PART('YEAR', t19.nep_cert_exp_date)*12 + DATE_PART('MONTH', t19.nep_cert_exp_date)) nep_end_date_opr_month
        , (t20.net_cert_date IS NOT NULL)::INT net_tf
        , t20.net_cnt
        , ((t0.base_y)*12 + t0.base_m) - (DATE_PART('YEAR', t20.net_cert_exp_date)*12 + DATE_PART('MONTH', t20.net_cert_exp_date)) net_end_date_opr_month
        , (t20.conglomerate IS NOT NULL)::INT net_conglomerate_tf
        , (t21.haccp_cert_date_cnt > 0)::int as haccp_tf -- haccp 인증 횟수
        , t21.haccp_cert_date_cnt -- haccp 인증 횟수
        , t21.haccp_cert_exp_date_cnt -- 최종 만료된 인증 개수
        , CASE WHEN t21.max_cert_exp_date <= (t0.base_ym - INTERVAL '1 month') THEN pulse.DATE_DIFF_MONTH(t21.max_cert_exp_date, t21.min_cert_date)
             WHEN t21.max_cert_exp_date > (t0.base_ym - INTERVAL '1 month') THEN pulse.DATE_DIFF_MONTH(t0.base_ym, t21.min_cert_date)
             ELSE NULL
             END haccp_max_duration_month -- haccp 인증 최대 유지 기간
        , t24.factory_opr_month
        , t24.factory_tf
        FROM pulse.{frame_name} t0
        LEFT JOIN inno_calc t1 ON t0.id_seq = t1.id_seq AND t0.base_ym = t1.base_ym
        LEFT JOIN main_calc t2 ON t0.id_seq = t2.id_seq AND t0.base_ym = t2.base_ym
        LEFT JOIN ven_calc t3 ON t0.id_Seq = t3.id_seq AND t0.base_ym = t3.base_ym
        LEFT JOIN (SELECT * FROM comsale WHERE rn = 1) t4 ON t0.id_seq = t4.id_seq AND t0.base_ym >= t4.comsale_cert_date
        LEFT JOIN sbg t5 ON t0.id_seq = t5.id_seq and t0.base_ym = t5.base_ym
        LEFT JOIN ysbg t6 ON t0.id_seq = t6.id_seq AND t0.base_ym = t6.base_ym
        LEFT JOIN trade t7 ON t0.id_seq = t7.id_seq and t0.base_ym = t7.base_ym
        LEFT JOIN resoven_calc t8 ON t0.id_seq = t8.id_seq AND t0.base_ym = t8.base_ym
        LEFT JOIN (SELECT id_seq, max(cert_date) as cert_date FROM unv_soven GROUP BY id_seq) t9 ON t0.id_seq = t9.id_seq AND (t0.base_ym) >= cert_date
        LEFT JOIN (SELECT id_seq, MAX(permission_date)::DATE permission_date FROM unv_mois GROUP BY id_seq) t10 ON t0.id_seq = t10.id_seq AND (t0.base_ym) >= permission_date 
        LEFT JOIN research_1 t14 ON t0.id_seq = t14.id_seq and t0.base_ym = t14.base_ym
        LEFT JOIN (SELECT id_seq,base_ym, ROUND (CAST(AVG(lab_scale) AS NUMERIC), 0) AS avg_lab_scale FROM lab_scale_tbl GROUP BY id_seq,base_ym) t15 ON t0.id_seq = t15.id_seq and t0.base_ym = t15.base_ym
        LEFT JOIN adv_tech t16 ON t0.id_seq = t16.id_seq AND t0.base_ym = t16.base_ym
        LEFT JOIN green_product t17 ON t0.id_seq = t17.id_seq
        LEFT JOIN (SELECT * FROM nep_calc WHERE rn = 1) t19 ON t0.id_seq = t19.id_seq AND t0.base_ym = t19.base_ym
        LEFT JOIN (SELECT * FROM net_calc WHERE rn = 1) t20 ON t0.id_seq = t20.id_seq AND t0.base_ym = t20.base_ym
        LEFT JOIN research_2 t23 ON t0.id_seq = t23.id_seq and t0.base_ym = t23.base_ym
        LEFT JOIN haccp t21 ON t0.id_seq = t21.id_seq AND t0.base_ym = t21.base_ym
        LEFT JOIN factory t24 ON t0.id_seq = t24.id_seq AND t0.base_ym = t24.base_ym
        WHERE t0.id_seq IS NOT NULL
        )

        , last_tbl AS (
        SELECT t0.seq
        , t0.id_seq
        , t0.base_ym
        , t0.default_tf
        , t0.innobiz_cert_date_tf
        , t0.innobiz_cert_date_cnt
        , t0.innobiz_cert_exp_date_tf
        , t0.mainbiz_cert_date_tf
        , t0.mainbiz_cert_date_cnt
        , t0.mainbiz_cert_exp_date_tf
        , t0.venture_cert_date_tf
        , t0.venture_cert_date_cnt
        , t0.venture_cert_exp_date_tf
        , t0.comsale_join_date_tf
        , t0.comsale_join_date_opr_month
        , t0.smallgiant_brand_tf
        , t0.smallgiant_brand_cnt
        ,case when smallgiant_brand_opr_month is null then null 
         else greatest(t0.smallgiant_brand_opr_month,0) end as smallgiant_brand_opr_month  
        , t0.sbg_year_tf
        , t0.sbg_year_cnt
        ,case when sbg_year_opr_month is null then null 
         else greatest(t0.sbg_year_opr_month,0) end as sbg_year_opr_month
        , t0.trade_tf
        , t0.resoven_cert_date_tf
        , t0.soven_cert_date_tf
        , t0.mois_permission_date_tf
        , t0.research_lab_seq_tf
        , t0.lab_cnt
        , t0.research_lab_type
        , t0.avg_lab_scale
        , t0.lab_cnt_avg_tf
        , t0.comsale_status comsale_status_tf
        , t0.green_product_tf
        , t0.innobiz_cert_end_date_opr_month
        , t0.nep_tf
        , t0.nep_cnt
        , t0.nep_end_date_opr_month
        , t0.net_tf
        , t0.net_cnt
        , t0.net_end_date_opr_month
        , t0.net_conglomerate_tf
        , t0.haccp_tf
        , t0.haccp_cert_date_cnt
        , t0.haccp_cert_exp_date_cnt
        , t0.haccp_max_duration_month
        , t0.adv_tech_part_manu_tf
        , t0.adv_tech_part_service_tf
        , t0.factory_tf
        , t0.factory_opr_month
        , ((t0.innobiz_cert_date_tf + t0.mainbiz_cert_date_tf + t0.venture_cert_date_tf + t0.net_tf + (t0.lab_cnt >0)::INT) > 0 + t0.adv_tech_part_manu_tf + t0.adv_tech_part_service_tf)::INT tech_cert_tf
        , (t0.innobiz_cert_date_tf + t0.mainbiz_cert_date_tf + t0.venture_cert_date_tf + t0.net_tf + (t0.lab_cnt >0)::INT + t0.adv_tech_part_manu_tf + t0.adv_tech_part_service_tf)::INT tech_cert_cnt
        , ((t0.green_product_tf + t0.nep_tf) > 0)::INT product_cert_tf
        , (t0.green_product_tf + t0.nep_tf)::INT product_cert_cnt
        , ((t0.smallgiant_brand_tf + t0.sbg_year_tf + t0.comsale_join_date_tf + t0.trade_tf) > 0)::INT biz_cert_tf
        , (t0.smallgiant_brand_tf + t0.sbg_year_tf + t0.comsale_join_date_tf + t0.trade_tf)::INT biz_cert_cnt
        , ((t0.resoven_cert_date_tf + t0.soven_cert_date_tf + t0.mois_permission_date_tf) > 0)::INT social_cert_tf
        , (t0.resoven_cert_date_tf + t0.soven_cert_date_tf + t0.mois_permission_date_tf)::INT social_cert_cnt
        FROM rst t0
        )

        SELECT t0.*
        , ((t0.tech_cert_tf + t0.product_cert_tf + t0.biz_cert_tf + t0.social_cert_tf) > 0)::INT total_cert_tf
        , (t0.tech_cert_tf + t0.product_cert_tf + t0.biz_cert_tf + t0.social_cert_tf)::INT total_cert_cnt
        FROM last_tbl t0
        WHERE id_seq IS NOT NULL;
        """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_certification_modified.parquet'), index=False)


def unv_company_certification_est_opr_month1(db_connection, frame_name,store_dir):
    """
    adv_tech_est_opr_month -- 첨단기술기업 최초지정일부터 설립일까지 기간
    innobiz_cert_est_opr_month -- 감시일 기준 이노비즈 최초 유효기간 시작일부터 설립일까지 거리
    mainbiz_cert_est_opr_month -- 감시일 기준 메인비즈 최초 유효기간 시작일부터 설립일까지 거리
    foreign_cert_est_opr_month -- 해외인증정보 최초 신청일부터 설립일까지 거리
    export_potent_cert_est_opr_month -- 수출유망중소기업 인증 시작일부터 설립일까지 거리
    nep_est_opr_month -- 신제품 최초 인증일부터 설립일까지 거리
    net_est_opr_month  -- 신기술 최초 인증일부터 설립일까지 거리
    venture_est_opr_month -- 벤처 인증일부터 설립일까지 거리
    """
    cur = db_connection.cursor()

    query = f"""

    WITH adv_tech AS(
    SELECT id_seq, adv_tech_date, adv_tech_exp_date
    FROM unv_adv_tech_new 
    WHERE adv_tech_date != '1900-01-01'::DATE
    OR adv_tech_exp_date != '1900-01-01'::DATE
    )

    , adv_tech_calc AS(
    SELECT DISTINCT base_ym, id_seq
    , MIN(adv_tech_date) OVER (PARTITION BY id_seq,  base_ym) adv_tech_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.adv_tech_date, a.adv_tech_exp_date 
                FROM pulse.{frame_name} t0 
                LEFT JOIN adv_tech a ON t0.id_seq = a.id_seq AND adv_tech_date <= t0.base_ym) t0
    )

    , inno AS (
    SELECT id_seq, cert_date, cert_exp_date
    FROM unv_innobiz
    WHERE cert_date != '1900-01-01'::DATE
    OR cert_exp_date != '1900-01-01'::DATE
    )


    , inno_calc AS (
    SELECT DISTINCT base_ym, id_seq
    , MIN(cert_date) OVER (PARTITION BY id_seq,  base_ym) inno_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.cert_date, a.cert_exp_date	
                FROM pulse.{frame_name} t0 
                LEFT JOIN inno a ON t0.id_seq = a.id_seq AND cert_date <= t0.base_ym) t0
    )

    , main AS (
    SELECT id_seq, cert_start_date, cert_end_date
    FROM unv_mainbiz
    WHERE cert_start_date != '1900-01-01'::DATE
    OR cert_end_date != '1900-01-01'::DATE
    )

    , main_calc AS (
    SELECT base_ym, id_seq
    , MIN(cert_start_date) OVER (PARTITION BY id_seq,  base_ym) mainbiz_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.cert_start_date, a.cert_end_date
                FROM pulse.{frame_name} t0 
                LEFT JOIN main a ON t0.id_seq = a.id_seq AND cert_start_date <= t0.base_ym) a
    )
    , nep AS(
    SELECT id_seq, nep_date, nep_exp_date
    FROM unv_nep
    WHERE nep_date != '1900-01-01'::DATE
    OR nep_exp_date != '1900-01-01'::DATE
    )

    , nep_calc AS(
    SELECT DISTINCT base_ym, id_seq
    , ROW_NUMBER() OVER (PARTITION BY id_seq, base_ym) rn
    , MIN(nep_date) OVER (PARTITION BY id_seq,  base_ym) nep_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.nep_date, a.nep_exp_date 
                FROM pulse.{frame_name} t0
              LEFT JOIN nep a ON t0.id_seq = a.id_seq AND nep_date <= t0.base_ym) a
    )

    , net AS(
    SELECT id_seq
    , net_date
    , net_exp_date
    , net_scale
    FROM unv_net
    WHERE net_date != '1900-01-01'::DATE
    OR net_exp_date != '1900-01-01'::DATE
    )

    , net_calc AS(
    SELECT DISTINCT base_ym, id_seq
    , ROW_NUMBER() OVER (PARTITION BY id_seq, base_ym) rn
    , COUNT(net_date) OVER (PARTITION BY id_seq,  base_ym) net_cnt
    , MIN(net_date) OVER (PARTITION BY id_seq,  base_ym) net_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.net_date, a.net_exp_date , a.net_scale
                FROM pulse.{frame_name} t0
              LEFT JOIN net a ON t0.id_seq = a.id_seq AND net_date <= t0.base_ym) a
    )

    , ven AS (
    SELECT id_seq, venture_cert_date, venture_cert_exp_date
    FROM unv_venture_detail
    WHERE venture_cert_date != '1900-01-01'::DATE
    OR venture_cert_exp_date != '1900-01-01'::DATE
    )

    , ven_calc AS (
    SELECT DISTINCT base_ym, id_seq
    , MIN(venture_cert_date) OVER (PARTITION BY id_seq,  base_ym) venture_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.venture_cert_date, a.venture_cert_exp_date
                FROM pulse.{frame_name} t0 
                LEFT JOIN ven a	ON t0.id_seq = a.id_seq AND venture_cert_date <= t0.base_ym) a
    )
    , haccp AS (
    SELECT id_seq, cert_date, cert_exp_date
    FROM unv_haccp
    WHERE cert_date != '1900-01-01'::DATE
    OR cert_exp_date != '1900-01-01'::DATE
    )


    , haccp_calc AS (
    SELECT DISTINCT base_ym, id_seq
    , MIN(cert_date) OVER (PARTITION BY id_seq,  base_ym) haccp_cert_date
    FROM (SELECT  base_ym, t0.id_seq, a.cert_date, a.cert_exp_date	
                FROM pulse.{frame_name} t0 
                LEFT JOIN haccp a ON t0.id_seq = a.id_seq AND cert_date <= t0.base_ym) t0
    )


    , rst AS(
    SELECT DISTINCT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , pulse.DATE_DIFF_MONTH(t2.adv_tech_cert_date, t1.est_date) adv_tech_est_opr_month
    , pulse.DATE_DIFF_MONTH(t3.inno_cert_date, t1.est_date) innobiz_cert_est_opr_month
    , pulse.DATE_DIFF_MONTH(t4.mainbiz_cert_date, t1.est_date) mainbiz_cert_est_opr_month
    , pulse.DATE_DIFF_MONTH(t7.nep_cert_date, t1.est_date) nep_est_opr_month
    , pulse.DATE_DIFF_MONTH(t8.net_cert_date, t1.est_date) net_est_opr_month
    , pulse.DATE_DIFF_MONTH(t9.venture_cert_date, t1.est_date) venture_est_opr_month
    , pulse.DATE_DIFF_MONTH(t10.haccp_cert_date, t1.est_date) haccp_est_opr_month
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT id_seq, est_date FROM unv_company) t1 ON t0.id_seq = t1.id_seq
    LEFT JOIN adv_tech_calc t2 ON t0.id_seq = t2.id_seq AND t0.base_ym = t2.base_ym
    LEFT JOIN inno_calc t3 ON t0.id_seq = t3.id_seq AND t0.base_ym = t3.base_ym
    LEFT JOIN main_calc t4 ON t0.id_seq = t4.id_seq AND t0.base_ym = t4.base_ym    
    LEFT JOIN nep_calc t7 ON t0.id_seq = t7.id_seq AND t0.base_ym = t7.base_ym
    LEFT JOIN net_calc t8 ON t0.id_seq = t8.id_seq AND t0.base_ym = t8.base_ym
    LEFT JOIN ven_calc t9 ON t0.id_seq = t9.id_seq AND t0.base_ym = t9.base_ym
    LEFT JOIN haccp_calc t10 ON t0.id_seq = t10.id_seq AND t0.base_ym = t10.base_ym
    )


    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , CASE WHEN t0.adv_tech_est_opr_month < 0 THEN 0
           ELSE t0.adv_tech_est_opr_month
        END adv_tech_est_opr_month
    , CASE WHEN t0.innobiz_cert_est_opr_month < 0 THEN 0 
                 ELSE t0.innobiz_cert_est_opr_month
      END innobiz_cert_est_opr_month
    , CASE WHEN t0.mainbiz_cert_est_opr_month < 0 THEN 0 
                 ELSE t0.mainbiz_cert_est_opr_month
      END mainbiz_cert_est_opr_month
    , CASE WHEN t0.nep_est_opr_month < 0 THEN 0 
                 ELSE t0.nep_est_opr_month
        END nep_est_opr_month
    , CASE WHEN t0.net_est_opr_month < 0 THEN 0 
                 ELSE t0.net_est_opr_month
        END net_est_opr_month
    , CASE WHEN t0.venture_est_opr_month < 0 THEN 0  
                 ELSE t0.venture_est_opr_month
        END venture_est_opr_month
    , CASE WHEN t0.haccp_est_opr_month < 0 THEN 0  
                 ELSE t0.haccp_est_opr_month
        END haccp_est_opr_month
    FROM rst t0
    WHERE id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_certification_est_opr_month1.parquet'), index=False)

def unv_company_certification_est_opr_month2(db_connection, frame_name,store_dir):
    """
    soven_est_opr_month -- 사회적기업 인증부터 설립일까지 거리
    resoven_est_opr_month -- 예비사회적기업 인증부터 설립일까지 거리
    """
    cur = db_connection.cursor()

    query = f"""

    WITH resoven AS (
    SELECT id_seq, cert_date, cert_exp_date
    FROM unv_resoven
    WHERE (date_part('year', cert_exp_date) - date_part('year', cert_date)) = 3
    )
    , resoven_calc AS (
    SELECT DISTINCT base_ym, id_seq
    , MIN(cert_date) resoven_cert_date
    FROM (SELECT DISTINCT base_ym, t0.id_seq, a.cert_date, a.cert_exp_date
                            FROM pulse.{frame_name} t0 
                            LEFT JOIN resoven a ON t0.id_seq = a.id_seq AND cert_date <= t0.base_ym) a
    GROUP BY base_ym, id_seq
    )
    ,soven AS (
    SELECT id_seq, max(cert_date) as cert_date FROM unv_soven GROUP BY id_seq
    )

    , rst AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , pulse.DATE_DIFF_MONTH(t3.cert_date, t1.est_date) soven_est_opr_month
    , pulse.DATE_DIFF_MONTH(t2.resoven_cert_date, t1.est_date) resoven_est_opr_month
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT id_seq, est_date FROM unv_company) t1 ON t0.id_seq = t1.id_seq
    LEFT JOIN resoven_calc t2 ON t0.id_seq = t2.id_seq AND t0.base_ym = t2.base_ym
    LEFT JOIN soven t3 ON t0.id_seq = t3.id_seq AND (t0.base_ym) >= t3.cert_date
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , CASE WHEN t0.soven_est_opr_month < 0 THEN 0
                             ELSE t0.soven_est_opr_month
        END soven_est_opr_month
    , CASE WHEN t0.resoven_est_opr_month < 0 THEN 0
                             ELSE t0.resoven_est_opr_month
        END resoven_est_opr_month
    FROM rst t0
    WHERE id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_certification_est_opr_month2.parquet'), index=False)


def unv_company_man1(db_connection, frame_name, nps_name, store_dir):
    """
    manpower_seq_tf -- 조회시점 국민연금 가입 사업장 여부
    stream_month_tf -- 조회시점까지 NPS데이터 연속여부
    nps_end_opr_month -- NPS 소멸 후 경과 기간
    emp_inde_crease_cnt -- 1년전 대비 감시일 이전 고용인원 변화
    majority_retired_tf -- 1년전 대비 감시일 이전 과반퇴사 여부
    salary_tf -- 감시일 기준 금여수준 최저시급+10만원 초과여부
    base_retire_ratio_tf -- 1년전 고용인원 대비 감시일 누적 퇴사자 과반 여부
    avg_salary_by_base_period_avg_tf -- 감시일 기준 임금 수준 평균 초과 여부
    nps_end_opr_month_avg_tf -- NPS 소멸 후 경과기간 평균 초과 여부
    """
    cur = db_connection.cursor()

    query = f"""

    WITH man AS (
    SELECT seq
    , t0.id_seq
    , base_ym
    , default_tf
    , MAX((pulse.DATE_DIFF_MONTH(t0.base_ym, t1.ymd) = 2)::integer) AS manpower_seq_tf
    , MAX(t1.salary) AS salary
    , ((pulse.date_diff_month(max(t0.base_ym), max(t1.nps_join_date)) -1) = count(*) FILTER (WHERE t1.year IS NOT NULL))::integer AS stream_month_tf
    , (pulse.date_diff_month(t0.base_ym, MAX(t1.ymd)) -2) AS nps_end_opr_month
    , MAX(CASE WHEN pulse.date_diff_month(t0.base_ym, t1.ymd) = 2 THEN t1.emp_cnt
              ELSE 0
         END) 
     - MAX(CASE WHEN pulse.date_diff_month((t0.base_ym - '14 MONTHS'::INTERVAL)::DATE, t1.ymd) = 0 THEN t1.emp_cnt
                ELSE 0
           END) AS emp_inde_crease_cnt
    , MAX(CASE WHEN pulse.date_diff_month(t0.base_ym, t1.ymd) = 2 THEN t1.retired_cnt::integer
               ELSE 0
          END) AS base_retire_cnt
    , MAX(CASE WHEN pulse.date_diff_month((t0.base_ym - '14 MONTHS'::INTERVAL)::DATE, t1.ymd) = 0 THEN t1.emp_cnt
               ELSE 0
          END) AS ass_valt_emp_cnt
    , avg(t1.salary)::numeric AS avg_salary_by_base_period
    , sum(t1.retired_cnt) FILTER (WHERE t1.ymd BETWEEN (t0.base_ym - '14 MONTHS'::INTERVAL)::DATE AND (t0.base_ym - '2 MONTHS'::INTERVAL)::DATE) AS sum_retired_cnt
    , CASE WHEN count(t1.retired_cnt) = 0 THEN NULL::bigint
           ELSE count(t1.retired_cnt)
      END AS retired_cnt
    , MAX(t1.emp_cnt) FILTER (WHERE pulse.DATE_DIFF_MONTH(t0.base_ym, t1.ymd) = 2) AS base_ym_emp_cnt
    , MAX(t1.ymd) as max_ymd
    , MAX(t1.emp_cnt) as max_emp_cnt    
    FROM pulse.{frame_name} t0
    LEFT JOIN pulse.{nps_name} t1 ON t0.id_seq = t1.id_seq AND (t0.base_ym - '2 MONTHS'::INTERVAL)::DATE >= ymd
    GROUP BY seq, t0.id_seq, base_ym, default_tf
    )

    SELECT
    t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , manpower_seq_tf
    , stream_month_tf
    , nps_end_opr_month
    , CASE WHEN manpower_seq_tf IS NULL THEN NULL 
                 ELSE emp_inde_crease_cnt 
        END emp_inde_crease_cnt
    , CASE WHEN manpower_seq_tf IS NULL THEN NULL 
                 ELSE ((CASE WHEN ass_valt_emp_cnt > 0 THEN (base_retire_cnt / ass_valt_emp_cnt) 
                                         ELSE 0 
                                END) >= 0.5)::INT 
        END majority_retired_tf
    , avg_salary_by_base_period
    , (avg_salary_by_base_period > 2.16740)::INT salary_tf
    , CASE WHEN manpower_seq_tf IS NULL THEN NULL 
                 ELSE ((CASE WHEN base_ym_emp_cnt > 0 THEN (t0.sum_retired_cnt / t0.base_ym_emp_cnt) 
                                         ELSE 0 
                                END) >= 0.5)::INT 
        END base_retire_ratio_tf
    , CASE WHEN avg_salary_by_base_period IS NOT NULL AND (avg_salary_by_base_period > AVG(avg_salary_by_base_period) OVER ()) THEN 1
        WHEN avg_salary_by_base_period IS NOT NULL AND (avg_salary_by_base_period <= AVG(avg_salary_by_base_period) OVER ()) THEN 0
            ELSE NULL
        END avg_salary_by_base_period_avg_tf
    , CASE WHEN nps_end_opr_month IS NOT NULL AND (nps_end_opr_month > AVG(nps_end_opr_month) OVER ()) THEN 1
                 WHEN nps_end_opr_month IS NOT NULL AND (nps_end_opr_month <= AVG(nps_end_opr_month) OVER ()) THEN 0 
                 ELSE NULL
        END nps_end_opr_month_avg_tf
    , t0.max_emp_cnt
    , (t1.retired_cnt::numeric/t1.emp_cnt::numeric) as last_retired_rate
    FROM man t0
    left join pulse.{nps_name} as t1
    on t0.id_seq = t1.id_seq and t0.max_ymd = t1.ymd
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man1.parquet'), index=False)



def unv_company_man2(db_connection, frame_name, nps_name, store_dir):
    """
    agg_retired_cnt_ind_avg_tf -- 감시일 직전 6개월 동종산업 누적 퇴사자수 평균 초과 여부
    agg_joined_cnt_ind_avg_tf -- 감시일 직전 6개월 동종산업 누적 입사자수 평균 초과 여부
    """

    cur = db_connection.cursor()

    query = f"""

    WITH base AS (
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t1.ymd
    , ROW_NUMBER() OVER (PARTITION BY (t0.id_seq, t0.base_ym)) month_count
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t1.ymd BETWEEN (t0.base_ym - '14 months'::INTERVAL) AND (t0.base_ym - '2 months'::INTERVAL)
    WHERE t0.id_seq IS NOT NULL
    )

    , agg_cnt AS(
    SELECT t0.seq
    , t0.id_seq
    , base_ym
    , COUNT(month_count) cnt
    , SUM(retired_cnt) sum_retired_cnt 
    , SUM(joined_cnt) sum_joined_cnt
    FROM base t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t0.ymd = t1.ymd
    GROUP BY t0.seq, t0.id_seq, base_ym
    )


    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t1.sum_retired_cnt as agg_retired_cnt_ind
    , (t1.sum_retired_cnt > AVG(t1.sum_retired_cnt) OVER (PARTITION BY t2.ksic_code))::INT agg_retired_cnt_ind_avg_tf
    , t1.sum_joined_cnt as agg_joined_cnt_ind
    , (t1.sum_joined_cnt > AVG(t1.sum_joined_cnt) OVER (PARTITION BY t2.ksic_code))::INT agg_joined_cnt_ind_avg_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM agg_cnt WHERE cnt=12) t1 ON t0.seq = t1.seq
    LEFT JOIN (SELECT id_seq, ksic_code FROM unv_company) t2 ON t0.id_seq = t2.id_seq
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man2.parquet'), index=False)


def unv_company_man3(db_connection, frame_name, nps_name, store_dir):
    """
    employee_cnt_ind_avg_vol_tf -- 감시일 직전 6개월 고용인원 변동성 동종산업 평균 초과 여부
    retired_cnt_ind_avg_vol_tf -- 감시일 직전 6개월 간 퇴사인원 변동성 동종산업 평균 초과 여부
    joined_cnt_ind_avg_vol_tf -- 감시일 직전 6개월 간 입사인원 변동성 동종산업 평균 초과 여부
    salary_ind_avg_vol_tf -- 감시일 직전 6개월 간 임금 변동성 동종산업 평균 초과 여부
    """

    cur = db_connection.cursor()

    query = f"""

    WITH base AS (
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t1.ymd
    , ROW_NUMBER() OVER (PARTITION BY (t0.id_seq, t0.base_ym)) month_count
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t1.ymd BETWEEN (t0.base_ym - '14 months'::INTERVAL) AND (t0.base_ym - '2 months'::INTERVAL)
    WHERE t0.id_seq IS NOT NULL
    )

    , agg_cnt AS(
    SELECT t0.seq
    , t0.id_seq
    , base_ym
    , COUNT(month_count) cnt
    , STDDEV(emp_cnt) vol_employee_cnt
    , STDDEV(retired_cnt) vol_retired_cnt 
    , STDDEV(joined_cnt) vol_joined_cnt
    , STDDEV(salary::numeric) vol_salary
    FROM base t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t0.ymd = t1.ymd
    GROUP BY t0.seq, t0.id_seq, base_ym
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t1.vol_employee_cnt::numeric as employee_cnt_ind_6mon
    , (t1.vol_employee_cnt > AVG(t1.vol_employee_cnt) OVER (PARTITION BY t2.ksic_code))::INT employee_cnt_ind_avg_vol_tf
    , t1.vol_retired_cnt::numeric as retired_cnt_ind_6mon
    , (t1.vol_retired_cnt > AVG(t1.vol_retired_cnt) OVER (PARTITION BY t2.ksic_code))::INT retired_cnt_ind_avg_vol_tf
    , t1.vol_joined_cnt::numeric as joined_cnt_ind_6mon
    , (t1.vol_joined_cnt > AVG(t1.vol_joined_cnt) OVER (PARTITION BY t2.ksic_code))::INT joined_cnt_ind_avg_vol_tf
    , t1.vol_salary::numeric as salary_ind_6mon
    , (t1.vol_salary > AVG(t1.vol_salary) OVER (PARTITION BY t2.ksic_code))::INT salary_ind_avg_vol_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM agg_cnt WHERE cnt=12) t1 ON t0.seq = t1.seq
    LEFT JOIN (SELECT id_seq, ksic_code FROM unv_company) t2 ON t0.id_seq = t2.id_seq
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man3.parquet'), index=False)


def unv_company_man4(db_connection, frame_name, store_dir):
    """
    joined_rate -- 감시일 기준 입사자 수
    retired_rate -- 감시일 기준 퇴사자 수
    salary -- 감시일 기준 평균임금
    employee_cnt_avg_tf -- 감시일 기준 고용인원 평균 초과 여부
    retired_rate_avg_tf -- 감시일 기준 퇴사자수 평균 초과 여부
    joined_rate_avg_tf -- 감시일 기준 입사자수 평균 초과 여부
    salary_avg_tf -- 감시일 기준 평균임금 평균 초과 여부
    """
    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
    , t0.id_seq
    , base_ym
    , default_tf
    , t1.employee_cnt
    , (t1.joined_cnt::numeric / t1.employee_cnt::numeric)::numeric joined_rate
    , (t1.retired_cnt::numeric / t1.employee_cnt::numeric)::numeric retired_rate
    , t1.salary
    , (t1.employee_cnt > AVG(employee_cnt) OVER())::INT employee_cnt_avg_tf
    , ((t1.retired_cnt::numeric / t1.employee_cnt::numeric)::numeric > AVG((t1.retired_cnt::numeric / t1.employee_cnt::numeric)::numeric) OVER())::INT retired_rate_avg_tf
    , ((t1.joined_cnt::numeric / t1.employee_cnt::numeric)::numeric > AVG((t1.joined_cnt::numeric / t1.employee_cnt::numeric)::numeric) OVER())::INT joined_rate_avg_tf
    , 0 as salary_avg_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM unv_manpower WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq
        AND (pulse.date_diff_month(t0.base_ym, concat(t1.year, '-', t1.month, '-', '01')::date) = 2)
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man4.parquet'), index=False)


def unv_company_man5(db_connection, frame_name, nps_name, store_dir):
    """
    employee_cnt_ind_avg_tf -- 감시일 기준 고용인원 동종산업 평균 초과 여부
    retired_cnt_ind_avg_tf -- 감사일 기준 퇴사인원 동종산업 평균 초과 여부
    joined_cnt_ind_avg_tf -- 감사일 기준 입사인원 동종산업 평균 초과 여부
    salary_ind_avg_tf -- 감시일 기준 임금 수준 동종산업 평균 초과여부
    """

    cur = db_connection.cursor()

    query = f"""
    WITH base AS(
    SELECT t0.seq 
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , MAX(t1.ymd) max_ymd
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t1.ymd <= (t0.base_ym - '2 months'::INTERVAL)
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf
    )

    , nps_cnt AS(
    SELECT t0.seq 
    , t0.id_seq
    , t0.base_ym
    , t0.max_ymd
    , t1.emp_cnt
    , t1.joined_cnt
    , t1.retired_cnt
    , t1.salary
    FROM base t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t0.max_ymd = t1.ymd
    )
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf

    , (t1.emp_cnt > AVG(t1.emp_cnt) OVER (PARTITION BY t2.ksic_code))::INT employee_cnt_ind_avg_tf
    , t1.retired_cnt
    , (t1.retired_cnt > AVG(t1.retired_cnt) OVER (PARTITION BY t2.ksic_code))::INT retired_cnt_ind_avg_tf
    , t1.joined_cnt
    , (t1.joined_cnt > AVG(t1.joined_cnt) OVER (PARTITION BY t2.ksic_code))::INT joined_cnt_ind_avg_tf

    , (t1.salary > AVG(t1.salary) OVER (PARTITION BY t2.ksic_code))::INT salary_ind_avg_tf

    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM nps_cnt) t1 ON t0.seq = t1.seq
    LEFT JOIN (SELECT id_seq, ksic_code FROM unv_company) t2 ON t0.id_seq = t2.id_seq
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man5.parquet'), index=False)


def unv_company_man6(db_connection, frame_name, nps_name, store_dir):
    """
    retired_cnt_inde_crease_tf -- 감시일 기준 직전년도 대비 퇴사자 수 증감
    joined_cnt_inde_crease_tf -- 감시일 기준 직전년도 대비 입사자 수 증감
    """

    cur = db_connection.cursor()

    query = f"""

    WITH current_year AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t1.ymd
    , t1.emp_cnt employee_cnt
    , t1.retired_cnt
    , t1.joined_cnt
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND pulse.DATE_DIFF_MONTH(t0.base_ym, t1.ymd) = 2
    WHERE t0.id_seq Is NOT NULL
    )

    , previous_year AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t1.ymd
    , t1.emp_cnt employee_cnt
    , t1.retired_cnt
    , t1.joined_cnt
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0 ) t1 ON t0.id_seq = t1.id_seq AND pulse.DATE_DIFF_MONTH(t0.base_ym, t1.ymd) = 14
    WHERE t0.id_seq Is NOT NULL
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , CASE WHEN t0.retired_cnt IS NULL OR t1.retired_cnt IS NULL THEN NULL
                 WHEN  (t0.retired_cnt - t1.retired_cnt) > 0 THEN 'increase'
                 WHEN  (t0.retired_cnt - t1.retired_cnt) = 0 THEN 'constant'
                 WHEN  (t0.retired_cnt - t1.retired_cnt) < 0 THEN 'decrease'
        END retired_cnt_inde_crease_tf
    , CASE WHEN t0.joined_cnt IS NULL OR t1.joined_cnt IS NULL THEN NULL
                 WHEN  (t0.joined_cnt - t1.joined_cnt) > 0 THEN 'increase'
                 WHEN  (t0.joined_cnt - t1.joined_cnt) = 0 THEN 'constant'
                 WHEN  (t0.joined_cnt - t1.joined_cnt) < 0 THEN 'decrease'
        END joined_cnt_inde_crease_tf
    FROM current_year t0
    LEFT JOIN previous_year t1 ON t0.seq = t1.seq;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man6.parquet'), index=False)


def unv_company_man7(db_connection, frame_name, nps_name, store_dir):
    """
    nps_end_est_opr_month -- NPS 탈퇴부터 설립일까지 기간
    """

    cur = db_connection.cursor()

    query = f"""

WITH base AS (
         SELECT t0_1.id_seq,
            t1.est_date,
            t0_1.ymd,
            lag(t0_1.ymd, 1) OVER (PARTITION BY t0_1.id_seq ORDER BY t0_1.id_seq, t0_1.ymd) AS lag_ymd,
            pulse.date_diff_month(lag(t0_1.ymd, 1) OVER (PARTITION BY t0_1.id_seq ORDER BY t0_1.id_seq, t0_1.ymd), t0_1.ymd) AS diff
           FROM ((SELECT * FROM pulse.{nps_name} WHERE salary !=0) t0_1
             LEFT JOIN unv_company t1 ON ((t0_1.id_seq = t1.id_seq)))
          WHERE (t0_1.id_seq IS NOT NULL)
          ORDER BY t0_1.id_seq, t0_1.ymd
        ), rst AS (
         SELECT t0_1.seq,
            t0_1.id_seq,
            t1.est_date,
            t0_1.base_ym,
            t0_1.default_tf,
						max(t1.ymd) FILTER (WHERE ((t1.est_date <= t1.ymd))) AS last_nps_end_date,
            count(t1.diff) FILTER (WHERE ((t1.diff <> '-1'::integer) AND (t1.est_date <= t1.ymd))) AS nps_end_cnt,
            min(t1.ymd) FILTER (WHERE ((t1.diff <> '-1'::integer) AND (t1.est_date <= t1.ymd))) AS first_nps_end_date
           FROM (pulse.{frame_name} t0_1
             LEFT JOIN base t1 ON (((t0_1.id_seq = t1.id_seq) AND ((t0_1.base_ym - '2 months'::interval)::date >= t1.ymd))))
          WHERE (t0_1.id_seq IS NOT NULL)
          GROUP BY t0_1.seq, t0_1.id_seq, t0_1.base_ym, t0_1.default_tf, t1.est_date
        ), rst_1 as(
 SELECT t0.seq,
    t0.id_seq,
    t0.base_ym,
    t0.default_tf,
    t0.nps_end_cnt,
		(pulse.date_diff_month(t0.base_ym, t0.last_nps_end_date) <> 2)::bool::int as end_status_tf,
    pulse.date_diff_month(t0.first_nps_end_date, t0.est_date) AS nps_end_est_opr_month,
		(CASE 
	WHEN pulse.date_diff_month(t0.base_ym, t0.last_nps_end_date) <> 2 
	THEN pulse.date_diff_month(t0.last_nps_end_date, t0.est_date)
	ELSE null END) as nps_end_est_opr_month1 
   FROM rst t0 
	 )
	  SELECT t0.seq,
    t0.id_seq,
    t0.base_ym,
    t0.default_tf,
    t0.nps_end_cnt + COALESCE(t0.end_status_tf, 0) as nps_end_cnt,
    least(t0.nps_end_est_opr_month,t0.nps_end_est_opr_month1) AS nps_end_est_opr_month
   FROM rst_1 t0 ;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man7.parquet'), index=False)


def unv_company_man8(db_connection, frame_name, nps_name, store_dir):
    """
    avg_employee_cnt_diff -- 전 분기 대비 평균 고용인원 증감 수
    avg_joined_cnt_diff -- 전 분기 대비 평균 입사인원 증감 수
    avg_retired_cnt_diff -- 전 분기 대비 평균 퇴사인원 증감 수
    avg_salary_diff -- 전 분기 대비 평균임금 증감
    """

    cur = db_connection.cursor()

    query = f"""

    WITH current_quarter AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (AVG(t1.emp_cnt))::numeric avg_employee_cnt
    , (AVG(t1.retired_cnt))::numeric avg_retired_cnt
    , (AVG(t1.joined_cnt))::numeric avg_joined_cnt
    , (AVG(t1.salary::numeric))::numeric avg_salary
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t1.ymd BETWEEN (t0.base_ym - '5 MONTH'::INTERVAL)::DATE AND (t0.base_ym - '2 MONTH'::INTERVAL)::DATE
    WHERE t0.id_seq IS NOT NULL
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf
    )

    , previous_quarter AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (AVG(t1.emp_cnt))::numeric avg_employee_cnt
    , (AVG(t1.retired_cnt))::numeric avg_retired_cnt
    , (AVG(t1.joined_cnt))::numeric avg_joined_cnt
    , (AVG(t1.salary::numeric))::numeric avg_salary
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0 ) t1 ON t0.id_seq = t1.id_seq AND t1.ymd BETWEEN (t0.base_ym - '8 MONTH'::INTERVAL)::DATE AND (t0.base_ym - '5 MONTH'::INTERVAL)::DATE
    WHERE t0.id_seq IS NOT NULL
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (t0.avg_employee_cnt - t1.avg_employee_cnt) avg_employee_cnt_diff
    , (t0.avg_joined_cnt - t1.avg_joined_cnt) avg_joined_cnt_diff
    , (t0.avg_retired_cnt - t1.avg_retired_cnt) avg_retired_cnt_diff
    , (t0.avg_salary - t1.avg_salary) avg_salary_diff
    FROM current_quarter t0
    LEFT JOIN previous_quarter t1 ON t0.seq = t1.seq;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man8.parquet'), index=False)


def unv_company_man9(db_connection, frame_name, nps_name, store_dir):
    """
    quarter_employee_cnt_vol -- 당 분기 내 고용인원 변동성(표준편차)
    quarter_retired_cnt_vol -- 당 분기 내 퇴사인원 변동성(표준편차)
    quarter_joined_cnt_vol -- 당 분기 내 입사인원 변동성(표준편차)
    quarter_salary_vol -- 당 분기 내 임금 변동성(표준편차)
    """

    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , STDDEV(t1.emp_cnt) quarter_employee_cnt_vol
    , STDDEV(t1.retired_cnt) quarter_retired_cnt_vol
    , STDDEV(t1.joined_cnt) quarter_joined_cnt_vol
    , STDDEV(t1.salary::numeric) quarter_salary_vol
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT * FROM pulse.{nps_name} WHERE salary !=0) t1 ON t0.id_seq = t1.id_seq AND t1.ymd BETWEEN (t0.base_ym - '5 MONTH'::INTERVAL)::DATE AND (t0.base_ym - '2 MONTH'::INTERVAL)::DATE
    WHERE t0.id_seq IS NOT NULL
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man9.parquet'), index=False)


def unv_company_g2b_modified(db_connection, frame_name, store_dir):
    """
    fnl_sucsf_date_tf -- 감시일 기준 g2b 낙찰 여부
    fnl_sucsf_date_opr_month -- 최종낙찰시점과 감시일까지 경과기간
    fnl_sucsf_cnt -- 감시일 기준 g2b 낙찰 횟수
    cntrct_cncls_date_tf -- 감시일 기준 g2b 계약 여부
    cntrct_cncls_date_opr_month -- 최종계약시점과 감시일까지 경과기간
    cntrct_cncls_cnt -- 감시일 기준 g2b 계약 횟수
    cntrct_tf -- 감싱리 기준 최근 6개월 내 g2b 계약체결 유무
    private_cntrct_tf -- 감시일 기준 g2b 수의계약 여부
    lngtrm_cntrct_tf -- 감시일 기준 장기계속계약여부
    avg_prtcpt_cnt -- 감시일 기준 낙찰 평균 경쟁률
    avg_sucsfbid_rate -- 감시일 기준 평균 최종낙찰률
    fnl_sucsf_cnt_avg_tf -- 감시일 기준 g2b 낙찰 횟수 평균 초과 여부
    cntrct_cncls_cnt_avg_tf -- 감시일 기준 g2b 계약 횟수 평균 초과 여부
    cntrct_cncls_date_est_opr_month -- g2b 최초 계약일부터 설립일까지 기간
    cntrct_amt -- g2b 계약 금액
    cntrct_amt_avg_tf -- g2b 계약 금액 평균 초과 여부
    cntrct_amt_avg_diff -- g2b 계약 금액 평균과의 차이
    national_inst_tf -- g2b 계약기관 국가기관 여부
    bid_tf -- 감시일 기준 입찰 여부
    bid_date_opr_month -- 최종 입찰시점부터 감시일까지 경과기간
    bid_cnt -- 감시일기준 g2b 입찰 횟수
    bid_date_est_opr_month -- 설립일부터 최초 입찰일까지 경과기간
    bid_pass_rate -- 감시일 기준 입찰에서 낙찰 전환 개수
    quarter_cntrct_tf -- 분기 내 계약 여부
    quarter_fnl_sucsf_tf -- 분기 내 낙찰 여부
    quarter_bid_tf -- 분기 내 입찰 여부
    bid_types -- 입찰 유형
    """

    cur = db_connection.cursor()

    query = f"""

    WITH bb AS (
    SELECT DISTINCT id_seq
    FROM pulse.{frame_name}
    )
    , base AS (
    SELECT t0.* FROM unv_g2b_scs_bid t0
    LEFT JOIN bb ON t0.id_seq = bb.id_seq
    WHERE bb.id_seq IS NOT NULL
    )
    , g2b_base AS (
    SELECT DISTINCT t0.id_seq
    , t1.bid_ntce_no
    , t1.cntrct_ord
    , MAX(t1.cntrct_ord) OVER (PARTITION BY t0.id_seq, t0.bid_ntce_no) cntrcted_ord
    , t0.prtcpt_cnum
    , t1.cntrct_prd
    , t1.openg_date
    , t0.fnl_sucsf_date::DATE
    , t0.sucsfbid_rate
    , t1.cntrct_cncls_date
    , t1.cntrct_cncls_mthd_nm
    , t1.lngtrm_ctnu_div_nm
    , t1.cntrct_amt
    , t1.cntrct_instt_div_nm
    , t0.bid_type
    FROM base t0
    LEFT JOIN unv_g2b_cntrct_info t1 ON t0.bid_ntce_no = t1.bid_ntce_no AND t0.id_seq = t1.id_seq
    WHERE t0.bid_ntce_no IS NOT NULL AND t1.bid_ntce_no IS NOT NULL AND t0.bid_ntce_no NOT IN ('00', '01')
    )
    , g2b AS (
    SELECT * 
    FROM g2b_base t1
    WHERE t1.cntrcted_ord = t1.cntrct_ord
    )

    , rst AS(
    SELECT
    t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , MIN(openg_date) FILTER (WHERE openg_date <= base_ym) first_bid_date
    , MAX(openg_date) FILTER (WHERE openg_date <= base_ym) last_bid_date
    , COUNT(t1.*) FILTER (WHERE openg_date <=base_ym) bid_cnt
    , MIN(t1.fnl_sucsf_date) FILTER (WHERE fnl_sucsf_date <= base_ym) first_fnl_sucsf_date
    , MAX(fnl_sucsf_date) FILTER (WHERE fnl_sucsf_date <= base_ym) last_fnl_sucsf_date
    , COUNT(fnl_sucsf_date) FILTER (WHERE fnl_sucsf_date <= base_ym) fnl_sucsf_cnt
    , (AVG(prtcpt_cnum) FILTER (WHERE prtcpt_cnum IS NOT NULL))::numeric avg_prtcpt_cnt
    , (AVG(sucsfbid_rate::numeric) / 100)::numeric avg_sucsfbid_rate
    , MIN(cntrct_cncls_date) FILTER (WHERE cntrct_cncls_date <= base_ym) first_cntrct_cncls_date
    , MAX(cntrct_cncls_date) FILTER (WHERE cntrct_cncls_date <= base_ym) last_cntrct_cncls_date
    , COUNT(cntrct_cncls_date) FILTER (WHERE cntrct_cncls_date <= base_ym) cntrct_cncls_cnt
    , (STRING_AGG(DISTINCT cntrct_cncls_mthd_nm, ',') FILTER (WHERE cntrct_cncls_date <= base_ym) LIKE '%수의계약%')::INT private_cntrct_tf
    , (STRING_AGG(DISTINCT lngtrm_ctnu_div_nm, ',') FILTER (WHERE cntrct_cncls_Date <= base_ym) LIKE '%장기%')::INT lngtrm_cntrct_tf
    , SUM(t1.cntrct_amt) FILTER (WHERE cntrct_cncls_date <= base_ym) cntrct_amt
    , (STRING_AGG(t1.cntrct_instt_div_nm, ',') LIKE '%국가기관%')::INT national_inst_tf
    , COUNT(cntrct_cncls_date) FILTER (WHERE cntrct_cncls_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_cntrct_date_cnt
    , COUNT(fnl_sucsf_date) FILTER (WHERE fnl_sucsf_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_fnl_sucsf_date_cnt
    , COUNT(openg_date) FILTER (WHERE openg_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_openg_date_cnt
    , STRING_AGG(DISTINCT bid_type, ', ') bid_types
    FROM pulse.{frame_name} t0
    LEFT JOIN g2b t1 on t0.id_seq = t1.id_seq
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (t0.first_fnl_sucsf_date IS NOT NULL)::INT fnl_sucsf_date_tf
    , pulse.DATE_DIFF_MONTH(t0.base_ym, t0.last_fnl_sucsf_date) fnl_sucsf_date_opr_month
    , t0.fnl_sucsf_cnt
    , (t0.first_cntrct_cncls_date IS NOT NULL)::INT cntrct_cncls_date_tf
    , pulse.DATE_DIFF_MONTH(t0.base_ym, t0.last_cntrct_cncls_date) cntrct_cncls_date_opr_month
    , t0.cntrct_cncls_cnt
    , (t0.last_cntrct_cncls_date >= (t0.base_ym - '6 MONTHS'::INTERVAL))::INT cntrct_tf
    , t0.private_cntrct_tf
    , t0.lngtrm_cntrct_tf
    , t0.avg_prtcpt_cnt
    , t0.avg_sucsfbid_rate
    , CASE WHEN t0.fnl_sucsf_cnt > 0 AND (t0.fnl_sucsf_cnt > AVG(t0.fnl_sucsf_cnt) OVER()) THEN 1
           WHEN t0.fnl_sucsf_cnt > 0 AND (t0.fnl_sucsf_cnt <= AVG(t0.fnl_sucsf_cnt) OVER()) THEN 0
                 ELSE NULL
        END fnl_sucsf_cnt_avg_tf
    , CASE WHEN t0.cntrct_cncls_cnt > 0 AND (t0.cntrct_cncls_cnt > AVG(t0.cntrct_cncls_cnt) OVER()) THEN 1
           WHEN t0.cntrct_cncls_cnt > 0 AND (t0.cntrct_cncls_cnt <= AVG(t0.cntrct_cncls_cnt) OVER()) THEN 0
                 ELSE NULL
        END cntrct_cncls_cnt_avg_tf
    , CASE WHEN pulse.DATE_DIFF_MONTH(t0.first_cntrct_cncls_date, t1.est_date) < 0 THEN 0
                 ELSE pulse.DATE_DIFF_MONTH(t0.first_cntrct_cncls_date, t1.est_date)
        END cntrct_cncls_date_est_opr_month
    , t0.cntrct_amt
    , (t0.cntrct_amt > AVG(t0.cntrct_amt) OVER())::INT cntrct_amt_avg_tf
    , (AVG(t0.cntrct_amt) OVER() - t0.cntrct_amt) cntrct_amt_avg_diff
    , t0.national_inst_tf
    , (t0.first_bid_date IS NOT NULL)::INT bid_tf
    , pulse.DATE_DIFF_MONTH(t0.base_ym, t0.last_bid_date) bid_date_opr_month
    , t0.bid_cnt
    , CASE WHEN pulse.DATE_DIFF_MONTH(t0.first_bid_date, t1.est_date) < 0 THEN 0
                 ELSE pulse.DATE_DIFF_MONTH(t0.first_bid_date, t1.est_date)
        END bid_date_est_opr_month
    --, CASE WHEN t0.bid_cnt != 0 THEN (t0.fnl_sucsf_cnt::NUMERIC / t0.bid_cnt::NUMERIC)::numeric
    --             ELSE NULL
    --    END bid_pass_rate
    , (quarter_cntrct_date_cnt > 0 )::INT quarter_cntrct_tf
    , (quarter_fnl_sucsf_date_cnt > 0 )::INT quarter_fnl_sucsf_tf
    , (quarter_openg_date_cnt > 0 )::INT quarter_bid_tf
    , bid_types
    FROM rst t0
    LEFT JOIN (SELECT id_seq, est_date FROM unv_company) t1 ON t0.id_seq = t1.id_seq
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_g2b_modified.parquet'), index=False)


def unv_company_investment(db_connection, frame_name, store_dir):
    """
    inv_tf -- 투자유치 여부
    inv_type -- 투자유형
    inv_opr_month -- 최종 투자년 월부터 감시일까지의 경과기간
    inv_sum -- 감시일 기준 누적투자유치자금
    series_b_tf -- 감시일 기준 최종 투자단계 시리즈B이상 여부
    pre_ipo_tf -- 감시일 기준 최종 투자단계 프리IPO이상 여부
    inv_dscls_tf -- 투자정보 완전 공개 여부
    investor_cnt -- 투자자 수
    inv_num_amt -- 투자자수 대비 투자금액
    inv_sum_avg_tf -- 투자금액 평균 초과 여부
    inv_sum_avg_diff -- 투자금액 평균과의 거리(차이)
    """

    cur = db_connection.cursor()

    query = f"""

    WITH inv_base AS(
    SELECT id_seq
    , CASE WHEN (inv_year NOT IN(1900, 0, 202) AND inv_month != 0) THEN CONCAT(inv_year, '-', inv_month, '-01')::date
                 ELSE NULL 
        END inv_ymd
    , investor
    , inv_amount
    , REGEXP_REPLACE(inv_type, '\s+', '', 'g') inv_type
    , CASE WHEN (inv_year is not null AND inv_month is not null AND investor is not null AND inv_amount is not null AND inv_type is not null) THEN 1
        ELSE 0 END inv_dscls_tf
    , cardinality(string_to_array(investor, ','))::int AS investor_cnt
    FROM unv_investment
    WHERE inv_amount != -1
    )

    , rst AS(
    SELECT DISTINCT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (t1.inv_ymd IS NOT NULL)::INT inv_tf
    , ((DATE_PART('YEAR', t0.base_ym) - DATE_PART('YEAR', MAX(t1.inv_ymd)))*12 
        + (DATE_PART('MONTH', t0.base_ym) - DATE_PART('MONTH', MAX(t1.inv_ymd)))) AS inv_opr_month
    , REGEXP_REPLACE(inv_type, '\s+', '', 'g') inv_type
    , SUM(t1.inv_amount) FILTER (WHERE t1.inv_ymd::DATE <= t0.base_ym) AS inv_sum
    , (t1.inv_type IN ('시리즈 C', '시리즈C', '시리즈 D', '시리즈D', '시리즈 E', '시리즈E', '시리즈 F', '시리즈F', '시리즈 G', '시리즈G', '프리IPO', 'pre-IPO', 'Pre-IPO' ,'IPO', 'post-IPO', 'M&A'))::int AS series_b_tf
    , (t1.inv_type IN ('프리IPO', 'pre-IPO', 'Pre-IPO' ,'IPO', 'post-IPO', 'M&A'))::int AS pre_ipo_tf
    , t1.inv_dscls_tf
    , t1.investor_cnt
    FROM pulse.{frame_name} t0
    LEFT JOIN inv_base t1 ON t0.id_seq = t1.id_seq AND t1.inv_ymd <= t0.base_ym
    WHERE t0.id_seq IS NOT NULL
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf, t1.inv_ymd, inv_type, t1.inv_dscls_tf, t1.investor_cnt
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t0.inv_tf
    , CASE WHEN t0.inv_type IN ('프리IPO', 'pre-IPO', 'Pre-IPO') THEN '프리IPO'
                 WHEN t0.inv_type = '지원급' THEN '지원금'
                 ELSE t0.inv_type
      END inv_type
    , t0.inv_opr_month
    , t0.inv_sum
    , t0.series_b_tf
    , t0.pre_ipo_tf
    , t0.inv_dscls_tf
    , t0.investor_cnt
    , (t0.inv_sum / t0.investor_cnt) inv_num_amt
    , (t0.inv_sum > AVG(t0.inv_sum) OVER ())::INT inv_sum_avg_tf
    , ROUND(t0.inv_sum - AVG(t0.inv_sum) OVER (), 0) inv_sum_avg_diff
    FROM rst t0;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_investment.parquet'), index=False)

'''
def unv_company_rnd(db_connection, frame_name, store_dir):
    """
    rnd_seq_tf -- R&D 선정여부
    rnd_ing_cnt -- 감시일 기준 R&D 진행 개수
    rnd_seq_cnt -- R&D 선정 횟수
    rnd_project_amount_med_tf -- R&D 출연자금 중위값 초과 여부
    rnd_end_date_opr_month -- 최종 R&D 종료시점과 감시일 간 거리
    rnd_str_est_opr_month -- R&D 선정일부터 설립일까지 거리
    rnd_project_amount -- R&D 누적 출연자금
    rnd_agency_gov_tf -- R&D 관리기관 정부기관 여부
    """

    cur = db_connection.cursor()

    query = f"""

    WITH rnd AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (COUNT(t4.rnd_start_date) > 0)::INT rnd_seq_tf
    , COUNT(t4.rnd_start_date) rnd_seq_cnt
    , COUNT(t4.rnd_start_date) FILTER (WHERE base_ym BETWEEN t4.rnd_start_date AND t4.rnd_end_date) rnd_ing_cnt
    , pulse.DATE_DIFF_MONTH(base_ym, MAX(t4.rnd_end_date) FILTER (WHERE t0.base_ym >= t4.rnd_end_date)) rnd_end_date_opr_month
    , SUM(t4.project_amount) FILTER (WHERE t0.base_ym >= t4.rnd_end_date) rnd_project_amount
    , (SUM(t4.project_amount)  > PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY t4.project_amount))::INT rnd_project_amount_med_tf
    , pulse.DATE_DIFF_MONTH(MIN(t4.rnd_start_date) FILTER (WHERE t0.base_ym >= t4.rnd_start_date), t5.est_date) rnd_str_est_opr_month
    , STRING_AGG(DISTINCT t4.rnd_agency, ',') rnd_agency
    FROM pulse.{frame_name} t0
    LEFT JOIN unv_rnd t4 ON t0.id_seq = t4.id_seq AND t0.base_ym >= t4.rnd_start_date
    LEFT JOIN unv_company t5 ON t0.id_seq = t5.id_seq
    WHERE t0.id_seq IS NOT NULL
    GROUP BY  t0.id_seq, t0.base_ym, t0.default_tf, t0.seq, t5.est_date
    )

    , rst AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t0.rnd_seq_tf
    , t0.rnd_ing_cnt
    , t0.rnd_seq_cnt
    , t0.rnd_project_amount_med_tf
    , t0.rnd_end_date_opr_month
    , CASE WHEN t0.rnd_str_est_opr_month < 0 THEN 0
           ELSE t0.rnd_str_est_opr_month
      END rnd_str_est_opr_month
    , t0.rnd_project_amount
    , (REGEXP_MATCH(t0.rnd_agency, '(중소기업기술정보진흥원|한국산업기술진흥원|한국산업기술평가관리원)') IS NOT NULL)::INT rnd_agency_gov_tf
    FROM rnd t0
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t0.rnd_seq_tf
    , t0.rnd_ing_cnt
    , t0.rnd_seq_cnt
    , t0.rnd_project_amount_med_tf
    , t0.rnd_end_date_opr_month
    , t0.rnd_str_est_opr_month
    , t0.rnd_project_amount
    , t0.rnd_agency_gov_tf
    FROM rst t0
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_rnd.parquet'), index=False)
'''


def unv_company_articles(db_connection, frame_name, store_dir):
    """
    article_cnt -- 감시일까지 언론보도 횟수
    article_tf -- 감시일까지 언론보도 여부
    article_cnt_tf -- 감시일 기준 1년 내 언론보도 여부
    article_opr_month -- 최종 언론 보도일과 검시일 간 거리
    article_cnt_avg_tf -- 감시일가지 언론보도 횟수 평균 초과 여부
    """

    cur = db_connection.cursor()

    query = f"""
    WITH article_calc AS(
    SELECT t0.id_seq
    , t0.base_ym
    , COUNT(t1.title) article_cnt
    , MAX(t1.publish_datetime) max_article_ymd
    FROM pulse.{frame_name} t0
    INNER JOIN data.article t1 ON t0.id_seq = t1.id_seq AND t0.base_ym >= t1.publish_datetime
    GROUP BY t0.id_seq, t0.base_ym
    )

    , rst AS(
    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , CASE WHEN t1.article_cnt >=1 THEN 1
    ELSE 0 
    END article_tf
    , t1.article_cnt
    , (pulse.DATE_DIFF_MONTH(t0.base_ym, t1.max_article_ymd::DATE) <= 12)::INT article_cnt_tf
    , pulse.DATE_DIFF_MONTH(t0.base_ym, t1.max_article_ymd::DATE) article_opr_month
    FROM pulse.{frame_name} t0
    LEFT JOIN article_calc t1 ON t0.id_seq = t1.id_seq AND t0.base_ym = t1.base_ym
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t0.article_cnt
    , t0.article_tf
    , t0.article_cnt_tf
    , t0.article_opr_month
    , (article_cnt > AVG(article_cnt) OVER ())::INT article_cnt_avg_tf
    FROM rst t0
    WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_articles.parquet'), index=False)


def unv_company_total_cnt1(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (COUNT(t1.adv_tech_date) > 0)::INT adv_tech_tf
    , (COUNT(t2.bi_name) > 0)::INT bi_tf
    , (COUNT(t4.ceo_name) > 0)::INT ceo_name_tf
    , (COUNT(t4.company_information) > 0)::INT company_info_tf
    , (COUNT(t4.market) > 0)::INT market_tf
    , (COUNT(t4.address) > 0)::INT address_tf
    , (COUNT(t4.est_date) > 0)::INT est_date_tf
    , (COUNT(t4.ksic_code) > 0)::INT ksic_code_tf
    , (COUNT(t4.corporate_type) > 0)::INT corp_type_tf
    , (COUNT(t4.email) > 0)::INT email_tf
    , (COUNT(t5.cert_date) > 0)::INT comsale_tf
    , (COUNT(t6.copyright_reg_date) > 0)::INT cprgt_tf
    , (COUNT(t7.subs_start_dt) >0)::INT crowd_tf
    , (COUNT(t8.recu_dt) > 0)::INt crowd_security_tf
    , (COUNT(t9.design_app_date) > 0)::INT design_app_tf
    , (COUNT(t9.design_reg_date) FILTER (WHERE t9.design_reg_date <= t0.base_ym)> 0 )::INT design_reg_tf
    , (COUNT(t10.ta) > 0)::INT finance_tf
    , (COUNT(t11.cert_date) > 0)::INT haccp_tf
    FROM pulse.{frame_name} t0
      LEFT JOIN unv_adv_tech_new t1 ON t0.id_seq = t1.id_seq AND t0.base_ym >= t1.adv_tech_date
      LEFT JOIN unv_bi t2 ON t0.id_seq = t2.id_seq AND t0.base_ym >= t2.move_in_date 
      LEFT JOIN unv_company t4 ON t0.id_seq = t4.id_seq
      LEFT JOIN unv_comsale t5 ON t0.id_seq = t5.id_seq AND t0.base_ym >= t5.cert_date
      LEFT JOIN (select distinct id_seq, copyright_reg_date from unv_copyright order by id_seq, copyright_reg_date) t6 ON t0.id_seq = t6.id_seq AND  t0.base_ym >= t6.copyright_reg_date
     LEFT JOIN unv_crowdnet t7 ON t0.id_seq = t7.id_seq AND t0.base_ym >= t7.subs_start_dt
      LEFT JOIN unv_crowdnet_securities t8 ON t0.id_seq = t8.id_seq AND t0.base_ym >= t8.recu_dt
      LEFT JOIN unv_design t9 ON t0.id_seq = t9.id_seq AND t0.base_ym >= t9.design_app_date
      LEFT JOIN (SELECT id_seq, year, ta FROM unv_finance) t10 ON t0.id_seq = t10.id_seq AND (t0.base_y - 1) = t10.year
      LEFT JOIN unv_haccp t11 on t0.id_seq = t11.id_seq and t0.base_ym >= t11.cert_date
    WHERE t0.id_seq IS NOT NULL 
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_total_cnt1.parquet'), index=False)


def unv_company_total_cnt2(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""

    with molit_base as(
     select distinct on (t1.id_seq,t1.base_ym) t1.id_seq,t1.base_ym,t1.base_y,t2.pnu FROM
     pulse.{frame_name} t1
     left join unv_company t2
     on t1.id_seq = t2.id_seq)

     , molit as(
      select t1.id_seq,t1.base_ym,t1.pnu, t2.pblntf_pclnd from 
      molit_base t1
      left join unv_molit t2  
      on t1.pnu = t2.pnu and t2.pblntf_de >= TO_DATE(t1.base_y-1 || '-' || 1 || '-' || 1, 'YYYY-MM-DD')
      and t2.pblntf_de <=  TO_DATE(t1.base_y-1 || '-' || 12 || '-' || 31, 'YYYY-MM-DD')
      )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (COUNT(t12.fnl_sucsf_date) > 0)::INT g2b_sucsf_tf
    , (COUNT(t13.*) > 0)::INT green_product_tf
    , (COUNT(t14.*) > 0)::INT homepage_tf
    , (COUNT(t15.cert_date) >0)::INT inno_tf
    , (COUNT(t16.inv_year) > 0)::INT inv_tf
    , (COUNT(t17.cert_start_date) > 0)::INT main_tf
    , (COUNT(t19.permission_date) > 0)::INT mois_tf
    , (COUNT(t20.pblntf_pclnd) > 0)::INT pblntf_cnt
    , (COUNT(t31.cert_date) > 0)::INT resoven_tf
    , (COUNT(t35.cert_date) > 0)::INT soven_tf
    , (COUNT(t37.trademark_reg_date) FILTER (WHERE trademark_reg_date <= t0.base_ym) > 0)::INT trademark_reg_tf
    , (COUNT(t37.trademark_app_date) > 0)::INT trademark_app_tf
    , (COUNT(t38.initial_cert_date) > 0)::INT factory_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN (SELECT DISTINCT id_seq, fnl_sucsf_date FROM unv_g2b_scs_bid) t12 ON t0.id_seq = t12.id_seq AND t0.base_ym >= t12.fnl_sucsf_date
    LEFT JOIN unv_green_product_company t13 ON t0.id_seq = t13.id_seq
    LEFT JOIN unv_homepage_info t14 ON t0.id_seq = t14.id_seq
    LEFT JOIN unv_innobiz t15 ON t0.id_seq = t15.id_seq AND t0.base_ym >= t15.cert_date	
    LEFT JOIN unv_investment t16 ON t0.id_seq = t16.id_seq AND t0.base_y >= t16.inv_year
    LEFT JOIN unv_mainbiz t17 ON t0.id_seq = t17.id_seq AND t0.base_ym >= t17.cert_start_date
    LEFT JOIN unv_mois t19 ON t0.id_seq = t19.id_seq AND t0.base_ym >= t19.permission_date
    LEFT JOIN molit t20 ON t0.id_seq = t20.id_seq and t0.base_ym = t20.base_ym
    LEFT JOIN unv_resoven t31 ON t0.id_seq = t31.id_seq AND t0.base_ym >= t31.cert_date
    LEFT JOIN unv_soven t35 ON t0.id_seq = t35.id_seq AND t0.base_ym >= t35.cert_date
    LEFT JOIN unv_trademark t37 ON t0.id_seq = t37.id_seq AND t0.base_ym >= t37.trademark_app_date
    LEFT JOIN (select distinct id_seq, initial_cert_date from unv_factory_on) t38 ON t0.id_seq = t38.id_seq AND t0.base_ym >= t38.initial_cert_date
    WHERE t0.id_seq IS NOT NULL 
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;


    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_total_cnt2.parquet'), index=False)


def unv_company_total_cnt3(db_connection, frame_name, nps_name, store_dir):
    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (COUNT(t18.*) > 0)::INT manpower_tf
    , (COUNT(t24.nep_date) > 0)::INT nep_tf
    , (COUNT(t25.net_date) > 0)::INT net_tf
    , (COUNT(t26.*) > 0)::INT history_tf
    , (COUNT(t27.*) > 0)::INT addr_chng_tf
    , (COUNT(t28.due_date) > 0)::INT nts_tf
    , (COUNT(t29.patent_app_date) > 0)::INT patent_app_tf
    , (COUNT(t29.patent_reg_date) FILTER (WHERE t29.patent_reg_date <= t0.base_ym)  > 0)::INT patent_reg_tf
    , (COUNT(t30.*) > 0)::INT research_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN pulse.{nps_name} t18 ON t0.id_seq = t18.id_seq AND pulse.DATE_DIFF_MONTH(t0.base_ym, t18.ymd) = 2
    LEFT JOIN unv_nep t24 ON t0.id_seq = t24.id_seq AND t0.base_ym >= t24.nep_date
    LEFT JOIN unv_net t25 ON t0.id_seq = t25.id_seq AND t0.base_ym >= t25.net_date
    LEFT JOIN unv_new_history t26 ON t0.id_seq = t26.id_seq
    LEFT JOIN unv_nm_addr_history t27 ON t0.id_seq = t27.id_seq
    LEFT JOIN unv_nts t28 ON t0.id_seq = t28.id_seq AND t0.base_ym >= t28.due_date
    LEFT JOIN unv_patent t29 ON t0.id_seq = t29.id_seq AND t0.base_ym >= t29.patent_app_date
    LEFT JOIN unv_research_lab t30 ON t0.id_seq = t30.id_seq
    WHERE t0.id_seq IS NOT NULL 
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_total_cnt3.parquet'), index=False)


def unv_company_total_cnt4(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
        , t0.id_seq
        , t0.base_ym
        , t0.default_tf
        , (COUNT(t11.cntrct_cncls_date) > 0)::INT g2b_cntrct_tf
        , (COUNT(t33.rnd_start_date) > 0)::INT rnd_tf
        , (COUNT(t34.*) > 0)::INT sbg_tf
        , (COUNT(t36.*) > 0)::INT trade_tf
        , (COUNT(t38.utility_app_date) > 0)::INT utility_app_tf
        , (COUNT(t38.utility_reg_date) FILTER (WHERE utility_reg_date <= t0.base_ym)  > 0)::INT utility_reg_tf
        , (COUNT(t39.venture_cert_date) > 0)::INT venture_tf
        , (COUNT(t42.due_date) > 0)::INT wtx_tf

        , (COUNT(t44.*) > 0)::INT ysbg_tf
    FROM pulse.{frame_name} t0
        LEFT JOIN (SELECT DISTINCT id_seq, cntrct_cncls_date FROM unv_g2b_cntrct_info) t11 ON t0.id_seq = t11.id_seq AND t0.base_ym >= t11.cntrct_cncls_date
        LEFT JOIN (SELECT id_seq, min(rnd_start_date) as rnd_start_date from unv_ntis_rnd group by id_seq) t33 ON t0.id_seq = t33.id_seq AND t0.base_ym >= t33.rnd_start_date
        LEFT JOIN unv_sbg t34 ON t0.id_seq = t34.id_seq
        LEFT JOIN unv_trade_new t36 ON t0.id_seq = t36.id_seq
        LEFT JOIN unv_utility t38 ON t0.id_seq = t38.id_seq AND t0.base_ym >= t38.utility_app_date
        LEFT JOIN unv_venture_detail t39 ON t0.id_seq = t39.id_seq AND t0.base_ym >= t39.venture_cert_date
        LEFT JOIN unv_wtx t42 ON t0.id_seq = t42.id_seq AND t0.base_y >= t42.year_of_publication
        LEFT JOIN unv_ysbg t44 ON t0.id_seq = t44.id_seq AND t0.base_y >= t44.year 
    WHERE t0.id_seq IS NOT NULL 
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_total_cnt4.parquet'), index=False)


def unv_company_bi_crowdnet(db_connection, frame_name, store_dir):
    """
    bi_in_tf -- 창업보육센터 입주 여부
    bi_in_cnt -- 창업보육센터 입주 횟수
    bi_univ_tf -- 창업보육센터 대학교 소속 여부
    bi_capital -- 창업보육센터 수도권 여부
    bi_in_est_opr_month -- 창업보육센터 입주일부터 설립일까지 거리
    bi_in_opr_month -- 창업보육센터 입주일부터 감시일까지 거리
    crowd_tf -- 크라우드펀딩 참여 여부
    crowd_ac_nm_cnt -- 크라우드펀딩 중개업자 수
    crowd_subs_rate -- 크라우드펀딩 평균 청약률
    crowd_recu_amt -- 크라우드펀딩 모집가액
    crowd_recu_amt_avg_tf  -- 크라우드펀딩 모집가액 평균 초과 여부
    crowd_sub_amt -- 크라우드펀딩 청약금액
    crowd_sub_amt_avg_tf -- 크라우드펀딩 청약금액 평균 초과 여부
    crowd_issue_amt -- 크라우드펀딩 발행금액
    crowd_issue_amt_avg_tf -- 크라우드펀딩 발행금액 평균 초과 여부
    crowd_recu_est_opr_month -- 크라우드펀딩 모집일부터 설립일까지 거리
    crowd_issue_opr_month -- 크라우드펀딩 마지막 발행일부터 감시일까지 거리
    crowd_secn_type -- 크라우드펀딩 증권 구분
    crowd_recu_whcd -- 크라우드펀딩 모집 방법
    """

    cur = db_connection.cursor()

    query = f"""

    WITH bi AS(
    SELECT id_seq
    , bi_name
    , SPLIT_PART(bi_center_address, ' ',1) bi_center_region
    , move_in_date
    FROM unv_bi
    )

    , bi_calc AS(
    SELECT DISTINCT base_ym, id_seq
    , (COUNT(DISTINCT bi_name) >0)::INT bi_in_tf
    , COUNT(DISTINCT bi_name) bi_in_cnt
    , STRING_AGG(DISTINCT bi_name, ',') bi_center_name
    , STRING_AGG(DISTINCT bi_center_region, ',') bi_center_region
    , MIN(move_in_date)::DATE move_in_date
    FROM (SELECT base_ym, t0.id_seq, a.move_in_date, a.bi_name, a.bi_center_region
                FROM pulse.{frame_name} t0 
                LEFT JOIN bi a ON t0.id_seq = a.id_seq AND t0.base_ym >= a.move_in_date) a 
    GROUP BY id_seq, base_ym
    )

    , crowdnet AS(
    SELECT DISTINCT id_seq
    , ac_nm
    , subs_start_dt
    , subs_expry_dt
    , subs_rate
    , recu_totamt
    , subs_tamt
    , issu_tamt
    , issu_dt
    FROM unv_crowdnet
    )

    , crowdnet_calc AS(
    SELECT DISTINCT base_ym, id_seq
    , COUNT(DISTINCT ac_nm) crowd_ac_nm_cnt
    , (AVG(subs_rate::numeric)/100)::numeric crowd_subs_rate
    , SUM(recu_totamt) crowd_recu_amt
    , SUM(subs_tamt) crowd_sub_amt
    , SUM(issu_tamt) crowd_issue_amt
    , MAX(issu_dt) FILTER (WHERE issu_dt <= base_ym) crowd_issue_dt
    FROM (SELECT t0.base_ym, t0.id_seq, a.ac_nm, a.subs_start_dt, a.subs_expry_dt, a.subs_rate, a.recu_totamt, a.subs_tamt, a.issu_tamt, a.issu_dt 
                FROM pulse.{frame_name} t0
                LEFT JOIN crowdnet a ON t0.id_seq = a.id_seq AND t0.base_ym >= COALESCE(a.subs_start_dt, a.subs_expry_dt, a.issu_dt)) a
    GROUP BY id_seq, base_ym
    )


    , crowdnet_secu AS(
    SELECT id_seq
    , recu_dt
    , secn_type
    , recu_whcd
    FROM unv_crowdnet_securities
    )

    , crowdnet_secu_calc AS(
    SELECT DISTINCT base_ym, id_seq
    , STRING_AGG(DISTINCT recu_whcd, ',') crowd_recu_whcd
    , MIN(recu_dt) min_recu_dt
    , STRING_AGG(DISTINCT secn_type, ',') crowd_secn_type
    FROM (SELECT t0.base_ym, t0.id_seq, a.recu_dt, a.secn_type, a.recu_whcd
                FROM pulse.{frame_name} t0
                LEFT JOIN crowdnet_secu a ON t0.id_seq = a.id_seq AND t0.base_ym >= a.recu_dt) a
    GROUP BY id_seq, base_ym
    )

    , rst AS(
    SELECT t0.seq 
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , t1.bi_in_tf
    , t1.bi_in_cnt
    , (t1.bi_center_name LIKE '%대학%')::INT bi_univ_tf
    , (t1.bi_center_region ~ '서울|경기|인천')::INT bi_capital
    , CASE WHEN pulse.DATE_DIFF_MONTH(t1.move_in_date, t2.est_date) <0 THEN 0
                 ELSE pulse.DATE_DIFF_MONTH(t1.move_in_date, t2.est_date)
        END bi_in_est_opr_month
    , pulse.DATE_DIFF_MONTH(t0.base_ym, t1.move_in_date) bi_in_opr_month
    , (t3.crowd_ac_nm_cnt > 0)::INT crowd_tf
    , t3.crowd_ac_nm_cnt
    , t3.crowd_subs_rate
    , t3.crowd_recu_amt
    , (t3.crowd_recu_amt > AVG(t3.crowd_recu_amt) OVER ())::INT crowd_recu_amt_avg_tf
    , t3.crowd_sub_amt
    , (t3.crowd_sub_amt > AVG(t3.crowd_sub_amt) OVER ())::INT crowd_sub_amt_avg_tf
    , t3.crowd_issue_amt
    , (t3.crowd_issue_amt > AVG(t3.crowd_issue_amt) OVER ())::INT crowd_issue_amt_avg_tf
    , pulse.DATE_DIFF_MONTH(t4.min_recu_dt, t2.est_date) crowd_recu_est_opr_month
    , pulse.DATE_DIFF_MONTH(t0.base_ym, t3.crowd_issue_dt) crowd_issue_opr_month
    , t4.crowd_secn_type
    , t4.crowd_recu_whcd
    FROM pulse.{frame_name} t0
    LEFT JOIN bi_calc t1 ON t0.id_seq = t1.id_seq AND t0.base_ym = t1.base_ym
    LEFT JOIN (SELECT id_seq, est_date::DATE FROM unv_company) t2 ON t0.id_seq = t2.id_seq
    LEFT JOIN crowdnet_calc t3 ON t0.id_seq = t3.id_seq AND t0.base_ym = t3.base_ym
    LEFt JOIN crowdnet_secu_calc t4 ON t0.id_seq = t4.id_seq AND t0.base_ym = t4.base_ym
    )

    SELECT *
    FROM rst
    WHERE id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_bi_crowdnet.parquet'), index=False)


def unv_company_total_cnt3_1(db_connection, frame_name, nps_name, store_dir):
    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (COUNT(t24.nep_date) > 0)::INT nep_tf
    , (COUNT(t25.net_date) > 0)::INT net_tf
    , (COUNT(t26.*) > 0)::INT history_tf
    , (COUNT(t27.*) > 0)::INT addr_chng_tf
    , (COUNT(t28.due_date) > 0)::INT nts_tf
    , (COUNT(t30.*) > 0)::INT research_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN unv_nep t24 ON t0.id_seq = t24.id_seq AND t0.base_ym >= t24.nep_date
    LEFT JOIN unv_net t25 ON t0.id_seq = t25.id_seq AND t0.base_ym >= t25.net_date
    LEFT JOIN unv_new_history t26 ON t0.id_seq = t26.id_seq
    LEFT JOIN unv_nm_addr_history t27 ON t0.id_seq = t27.id_seq
    LEFT JOIN unv_nts t28 ON t0.id_seq = t28.id_seq AND t0.base_ym >= t28.due_date
    LEFT JOIN unv_research_lab t30 ON t0.id_seq = t30.id_seq
    WHERE t0.id_seq IS NOT NULL 
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_total_cnt3_1.parquet'), index=False)


def unv_company_total_cnt3_2(db_connection, frame_name, nps_name, store_dir):
    cur = db_connection.cursor()

    query = f"""

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , (COUNT(t18.*) > 0)::INT manpower_tf
    , (COUNT(t29.patent_app_date) > 0)::INT patent_app_tf
    , (COUNT(t29.patent_reg_date) FILTER (WHERE t29.patent_reg_date <= t0.base_ym)  > 0)::INT patent_reg_tf
    FROM pulse.{frame_name} t0
    LEFT JOIN pulse.{nps_name} t18 ON t0.id_seq = t18.id_seq AND pulse.DATE_DIFF_MONTH(t0.base_ym, t18.ymd) = 2
    LEFT JOIN unv_patent t29 ON t0.id_seq = t29.id_seq AND t0.base_ym >= t29.patent_app_date
    WHERE t0.id_seq IS NOT NULL 
    GROUP BY t0.seq, t0.id_seq, t0.base_ym, t0.default_tf;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_total_cnt3_2.parquet'), index=False)


def unv_company_man10(db_connection, frame_name, nps_name, store_dir):
    cur = db_connection.cursor()

    query = f"""
    with base_nps as(
    select distinct a.seq,a.id_seq,a.base_ym from pulse.{frame_name} as a inner join 
    pulse.{nps_name} as b
    on a.id_seq = b.id_seq and a.base_ym::Date >= (b.ymd + '2 months'::interval)::date
    ), 
    base as (
    select seq,id_seq,base_ym,
    date_trunc('month',(base_ym - (g * Interval '1 month'))::date)::date as ymd,
    14 - g as odr
    from base_nps as a cross join generate_series(2,13) as g

    ),
    base2 as (
    select base.*,
    COALESCE(nps.salary,1) as salary,
    COALESCE(nps.emp_cnt,1) as emp_cnt,
    COALESCE(nps.joined_cnt::numeric/nps.emp_cnt::numeric,0) as joined_cnt,
    COALESCE(nps.retired_cnt::numeric/nps.emp_cnt::numeric,0) as retired_cnt
    from base
    left join pulse.{nps_name} as nps
    on base.id_seq = nps.id_seq and base.ymd = nps.ymd
    order by id_seq,base_ym,ymd desc),
    stats AS (
        SELECT
            seq,
            avg(odr)::numeric AS avg_x,
            avg(salary::numeric)::numeric AS avg_y_salary,
            sum(odr * salary::numeric)::numeric AS sum_xy_salary,
            sum(odr * odr)::numeric AS sum_xx,
    				avg(emp_cnt)::numeric AS avg_y_emp_cnt,
            sum(odr * emp_cnt)::numeric AS sum_xy_emp_cnt,			
            count(*) AS n
        FROM base2
        GROUP BY seq
    ),
    regression AS (
        SELECT
            s.seq,
            (s.sum_xy_salary - s.n * s.avg_x * s.avg_y_salary)::numeric / (s.sum_xx - s.n * s.avg_x * s.avg_x)::numeric AS beta_1_salary,
            s.avg_y_salary - ((s.sum_xy_salary - s.n * s.avg_x * s.avg_y_salary)::numeric / (s.sum_xx - s.n * s.avg_x * s.avg_x)::numeric)::numeric * s.avg_x AS beta_0_salary,
    				 (s.sum_xy_emp_cnt- s.n * s.avg_x * s.avg_y_emp_cnt)::numeric / (s.sum_xx - s.n * s.avg_x * s.avg_x)::numeric AS beta_1_emp_cnt,
            s.avg_y_emp_cnt- ((s.sum_xy_emp_cnt - s.n * s.avg_x * s.avg_y_emp_cnt)::numeric / (s.sum_xx - s.n * s.avg_x * s.avg_x)::numeric)::numeric * s.avg_x AS beta_0_emp_cnt,
    				s.avg_y_salary,
    				s.avg_y_emp_cnt
        FROM stats s
    ),
    predicted AS (
        SELECT
            d.*,
            r.beta_1_salary,
            d.salary - (r.beta_0_salary + r.beta_1_salary * d.odr) AS salary_diff,
            r.beta_1_emp_cnt,
            d.emp_cnt - (r.beta_0_emp_cnt+ r.beta_1_emp_cnt * d.odr) AS emp_cnt_diff,
    				r.avg_y_salary,
    				r.avg_y_emp_cnt
        FROM base2 d
        JOIN regression r ON d.seq = r.seq
    ),
		rst as (
    SELECT d.seq,d.id_seq,d.base_ym,
    avg(d.salary::numeric)::numeric as salary,
    avg(d.emp_cnt::numeric)::numeric as emp_cnt,
    sum(d.joined_cnt::numeric)::numeric as joined_cum_cnt,
    sum(d.retired_cnt::numeric)::numeric as retired_cum_cnt,
    (avg(r.beta_1_salary::numeric)::numeric / avg(d.salary::numeric)) ::numeric as beta_salary,
    (avg(r.beta_1_emp_cnt::numeric)::numeric / avg(d.emp_cnt::numeric))::numeric as beta_emp_cnt,
    (avg((d.salary::numeric - r.avg_y_salary::numeric)^2)::numeric/11)::numeric as salary_std,
    (avg((d.emp_cnt::numeric - r.avg_y_emp_cnt::numeric)^2)::numeric/11)::numeric  as emp_cnt_std,
    (avg((d.salary::numeric - r.avg_y_salary::numeric)^2 * d.odr)::numeric/11) ::numeric as salary_std_wgted,
    (avg((d.emp_cnt::numeric - r.avg_y_emp_cnt::numeric)^2::numeric * odr::numeric)::numeric/11) ::numeric as emp_cnt_std_wgted
    FROM base2 d
    JOIN regression r ON d.seq = r.seq
    group by d.seq,d.id_seq,d.base_ym
		)
		select t0.seq,
		 t0.id_seq,
		 t0.base_ym,
		 t0.default_tf,
		 t1.salary as salary_mean,
		 t1.emp_cnt as emp_cnt_mean,
		 t1.joined_cum_cnt,
		 t1.retired_cum_cnt,
		 t1.beta_salary,
		 t1.beta_emp_cnt,
		 sqrt(t1.salary_std::numeric / (t1.salary::numeric^2))::numeric as salary_std,
		 sqrt(t1.emp_cnt_std::numeric / (t1.emp_cnt::numeric^2))::numeric as emp_cnt_std,
		 case when t1.salary_std = 0 then 0 else t1.salary_std_wgted::numeric/t1.salary_std::numeric end as salary_std_wgted,
		 case when t1.emp_cnt_std = 0 then 0 else t1.emp_cnt_std_wgted::numeric/t1.emp_cnt_std::numeric end as emp_cnt_std_wgted

		 from pulse.{frame_name} as t0 left join rst as t1
		 on t0.seq = t1.seq and t0.id_seq = t1.id_seq and t0.base_ym = t1.base_ym;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_man10.parquet'), index=False)


def unv_company_ipr(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""
    with b as (
                    select distinct id_seq from pulse.{frame_name}
            )
        , ptt (id_seq, category, app_date, reg_date, open_date) as (
                    select a.id_seq, 'patent', patent_app_date, patent_reg_date, patent_open_date
                    from b, unv_patent a
                    where a.id_seq = b.id_seq
            )
            , trd (id_seq, category, app_date, reg_date, open_date) as (
                    select a.id_seq, 'trademark', trademark_app_date, trademark_reg_date, NULL::DATE
                    from b, unv_trademark a
                    where a.id_seq = b.id_seq
            )
            , utl (id_seq, category, app_date, reg_date, open_date) as (
                    select a.id_seq, 'utility', utility_app_date, utility_reg_date, utility_open_date
                    from b, unv_utility a
                    where a.id_seq = b.id_seq
            )
            , dsn (id_seq, category, app_date, reg_date, open_date) as (
                    select a.id_seq, 'design', design_app_date, design_reg_date, design_open_date
                    from b, unv_design a
                    where a.id_seq = b.id_seq
            )
            , rights as (
                    select * from ptt
                    union all select * from trd
                    union all select * from utl
                    union all select * from dsn
            )
            , base as (
                    select seq, a.id_seq, b.category, default_tf, base_ym, base_y, base_m, b.app_date, b.reg_date, b.open_date
                    from pulse.{frame_name} a
                    left join rights b on a.id_seq = b.id_seq and a.base_ym >= COALESCE(b.reg_date, b.app_date, b.open_date)
            )
            , copyright_base as (
                    select distinct on (a.id_seq, a.copyright_reg_num)
                    a.id_seq, a.copyright_reg_num, a.copyright_class, e.cancelled, 
                    c.copyright_reg_date as min_date,
                    lead(c.copyright_reg_date) over (partition by a.copyright_reg_num order by a.copyright_reg_date) as abs_min_date,
                    c.copyright_reg_part as min_reg_part,
                    c.copyright_reg_contents as min_reg_content,
                    e.copyright_reg_date as max_date,
                    lead(e.copyright_reg_date) over (partition by a.copyright_reg_num order by a.copyright_reg_date) as abs_max_date,
                    e.copyright_reg_part as max_reg_part,
                    e.copyright_reg_contents as max_reg_content
                    from unv_copyright as a 
                    inner join lateral (
                    select b.copyright_reg_date, b.copyright_reg_part, b.copyright_reg_contents
                    from unv_copyright as b
                    where a.id_seq = b.id_seq and a.copyright_reg_num = b.copyright_reg_num
                    order by b.copyright_reg_date asc limit 1) as c
                    on true
                    inner join lateral (
                    select d.copyright_reg_date, d.copyright_reg_part, d.copyright_reg_contents, d.cancelled
                    from unv_copyright as d
                    where a.id_seq = d.id_seq and a.copyright_reg_num = d.copyright_reg_num
                    order by d.copyright_reg_date desc limit 1) as e
                    on true
                    order by a.id_seq, a.copyright_reg_num, a.copyright_reg_date desc
                    )
                    ,copyright as (
                    select 
                    t0.seq, t0.id_seq, t0.base_ym,t0.default_tf, 
                    STRING_AGG(DISTINCT t1.copyright_class, ',') copyright_class,
                    count(t1.*) as cprgt_cnt,
                    count(t1.*) filter (where pulse.date_diff_month(t0.base_ym, t1.min_date::Date) <= 3) as quarter_cprgt_cnt,
                    min(pulse.date_diff_month(t0.base_ym, t1.min_date::Date)) as copyright_opr_month
                     from 
                    pulse.{frame_name} as t0
                    inner join copyright_base as t1 
                    on t0.id_seq = t1.id_seq and t0.base_ym >= t1.min_date
                    and ((t1.max_date < t1.abs_min_date and t0.base_ym <= t1.abs_min_date) or (t1.max_date >= t1.abs_min_date) or (t1.abs_min_date is null))
                    where t1.cancelled = 'f' or (t1.cancelled = 't' and t0.base_ym <= t1.max_date)
                    group by t0.seq, t0.id_seq, t0.base_ym,t0.default_tf
                
                    )




    , rst AS(
                                    select
                                    base.seq
                                    , base.id_seq
                                    , base.base_ym
                                    , base.default_tf
                    , (count(*) filter ( where app_date <= base_ym and (reg_date is null or base_ym between app_date and reg_date) )  > 0)::int pending_app_ipr_tf
                    , (count(*) filter ( where reg_date <= base_ym ) > 0)::int regist_ipr_tf
                    , (count(*) filter ( where app_date is not null ) > 0)::int app_history_tf
              , pulse.date_diff_month(base_ym, max(app_date)) last_app_date_opr_month
              , pulse.date_diff_month(base_ym, max(reg_date)) last_reg_date_opr_month

              , count(*) filter ( where reg_date <= base_ym and category = 'patent' ) patent_cnt
              , count(*) filter ( where app_date <= base_ym and category = 'patent' ) patent_app_cnt
              , (count(*) filter ( where category = 'patent' and app_date <= base_ym and (reg_date is null or base_ym between app_date and reg_date) ) > 0)::int patent_app_date_tf
                    , (count(*) filter ( where reg_date <= base_ym and category = 'patent' ) > 0 )::int patent_reg_num_tf
                    , (count(*) filter ( where app_date is not null and category = 'patent' ) > 0 )::int patent_app_num_tf
              , pulse.date_diff_month(base_ym, max(app_date) filter (where category = 'patent')) patent_app_num_opr_month
              , pulse.date_diff_month(base_ym, max(reg_date) filter (where category = 'patent')) patent_reg_num_opr_month

              , count(*) filter ( where reg_date <= base_ym and category = 'utility' ) utility_cnt
              , count(*) filter ( where app_date <= base_ym and category = 'utility' ) utility_app_cnt
              , (count(*) filter ( where category = 'utility' and app_date <= base_ym and (reg_date is null or base_ym between app_date and reg_date) ) > 0)::int utility_app_date_tf
                    , (count(*) filter ( where reg_date <= base_ym and category = 'utility' ) > 0 )::int utility_reg_num_tf
                    , (count(*) filter ( where app_date is not null and category = 'utility' ) > 0 )::int utility_app_num_tf
              , pulse.date_diff_month(base_ym, max(app_date) filter (where category = 'utility')) utility_app_num_opr_month
              , pulse.date_diff_month(base_ym, max(reg_date) filter (where category = 'utility')) utility_reg_num_opr_month

              , count(*) filter ( where reg_date <= base_ym and category = 'design' ) design_cnt
              , count(*) filter ( where app_date <= base_ym and category = 'design' ) design_app_cnt
              , (count(*) filter ( where category = 'design' and app_date <= base_ym and (reg_date is null or base_ym between app_date and reg_date) ) > 0)::int design_app_date_tf
                    , (count(*) filter ( where reg_date <= base_ym and category = 'design' ) > 0 )::int design_reg_num_tf
                    , (count(*) filter ( where app_date is not null and category = 'design' ) > 0 )::int design_app_num_tf
              , pulse.date_diff_month(base_ym, max(app_date) filter (where category = 'design')) design_app_num_opr_month
              , pulse.date_diff_month(base_ym, max(reg_date) filter (where category = 'design')) design_reg_num_opr_month

              , count(*) filter ( where reg_date <= base_ym and category = 'trademark' ) trademark_cnt
              , count(*) filter ( where app_date <= base_ym and category = 'trademark' ) trademark_app_cnt
              , (count(*) filter ( where category = 'trademark' and app_date <= base_ym and (reg_date is null or base_ym between app_date and reg_date) ) > 0)::int trademark_app_date_tf
                    , (count(*) filter ( where reg_date <= base_ym and category = 'trademark' ) > 0 )::int trademark_reg_num_tf
                    , (count(*) filter ( where app_date is not null and category = 'trademark' ) > 0 )::int trademark_app_num_tf
              , pulse.date_diff_month(base_ym, max(app_date) filter (where category = 'trademark')) trademark_app_num_opr_month
              , pulse.date_diff_month(base_ym, max(reg_date) filter (where category = 'trademark')) trademark_reg_num_opr_month

                     , pulse.date_diff_month(max(reg_date) filter (where category = 'design'), t3.est_date) design_reg_est_opr_month
               , pulse.date_diff_month(max(app_date) filter (where category = 'design'), t3.est_date) design_app_est_opr_month
                     , pulse.date_diff_month(max(reg_date) filter (where category = 'patent'), t3.est_date) patent_reg_est_opr_month
                     , pulse.date_diff_month(max(app_date) filter (where category = 'patent'), t3.est_date) patent_app_est_opr_month
                     , COUNT(app_date) FILTER (WHERE category = 'design' AND reg_date IS NULL) design_reject_cnt
                     , pulse.DATE_DIFF_MONTH(base_ym, MAX(open_date) FILTER (WHERE category='design' AND open_date <= base_ym)) design_open_opr_month
                     , COUNT(DISTINCT app_date) FILTER (WHERE category = 'patent' AND app_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_patent_app_cnt
                     , COUNT(DISTINCT reg_date) FILTER (WHERE category = 'patent' AND reg_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_patent_reg_cnt
                     , COUNT(DISTINCT app_date) FILTER (WHERE category = 'trademark' AND app_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_trademark_app_cnt
                     , COUNT(DISTINCT reg_date) FILTER (WHERE category = 'trademark' AND reg_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_trademark_reg_cnt
                     , COUNT(DISTINCT app_date) FILTER (WHERE category = 'design' AND app_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_design_app_cnt
                     , COUNT(DISTINCT reg_date) FILTER (WHERE category = 'design' AND reg_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_design_reg_cnt
                     , COUNT(DISTINCT app_date) FILTER (WHERE category = 'utility' AND app_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_utility_app_cnt
                     , COUNT(DISTINCT reg_date) FILTER (WHERE category = 'utility' AND reg_date BETWEEN (base_ym - '3 MONTH'::INTERVAL)::DATE AND base_ym) quarter_utility_reg_cnt

            from base
                    LEFT JOIN (SELECT id_seq, est_date FROM unv_company) t3 ON base.id_seq = t3.id_seq
            group by base.seq, base.id_seq, base.base_ym, base.default_tf, base.base_y, base.base_m, est_date

    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , pending_app_ipr_tf
    , ((regist_ipr_tf + (COALESCE(t2.cprgt_cnt,0) >= 1)::int) != 0)::INT as regist_ipr_tf
    , app_history_tf
    , last_app_date_opr_month
    , LEAST(t0.last_reg_date_opr_month, t2.copyright_opr_month) as last_reg_date_opr_month
    , patent_app_date_tf
    , patent_app_num_tf
    , t0.patent_cnt
    , patent_reg_num_tf
    , patent_app_num_opr_month
    , patent_reg_num_opr_month
    , utility_app_date_tf
    , utility_app_num_tf
    , t0.utility_cnt
    , utility_reg_num_tf
    , utility_app_num_opr_month
    , utility_reg_num_opr_month
    , design_app_date_tf
    , design_app_num_tf
    , t0.design_cnt
    , design_reg_num_tf
    , design_app_num_opr_month
    , design_reg_num_opr_month
    , trademark_app_date_tf
    , trademark_app_num_tf
    , t0.trademark_cnt
    , trademark_reg_num_tf
    , trademark_app_num_opr_month
    , trademark_reg_num_opr_month
     , case when t0.trademark_app_cnt = 0 then null
     else t0.trademark_cnt::numeric / t0.trademark_app_cnt::numeric end as trademark_pass_rate
     , case when t0.design_app_cnt = 0  then null
    else t0.design_cnt::numeric / t0.design_app_cnt::numeric end as design_pass_rate
    , case when t0.patent_app_cnt = 0 then null
    else t0.patent_cnt::numeric / t0.patent_app_cnt::numeric end as patent_pass_rate
    , case when t0.utility_app_cnt = 0 then null 
    else t0.utility_cnt::numeric / t0.utility_app_cnt::numeric end as utility_pass_rate
    , (utility_app_num_opr_month > AVG(utility_app_num_opr_month) OVER ())::INT utility_app_num_opr_month_avg_tf
    , (t0.patent_cnt > AVG(t0.patent_cnt) OVER ())::INT patent_cnt_avg_tf
    , (t0.utility_cnt > AVG(t0.utility_cnt) OVER ())::INT utility_cnt_avg_tf
    , (t0.design_cnt > AVG(t0.design_cnt) OVER ())::INT design_cnt_avg_tf
    , CASE WHEN design_reg_est_opr_month < 0 THEN 0
                 ELSE design_reg_est_opr_month
      END design_reg_est_opr_month
    , CASE WHEN design_app_est_opr_month < 0 THEN 0
                 ELSE design_app_est_opr_month
      END design_app_est_opr_month
    , design_reject_cnt
    , CASE WHEN patent_reg_est_opr_month < 0 THEN 0
                 ELSE patent_reg_est_opr_month
      END patent_reg_est_opr_month
    , CASE WHEN patent_app_est_opr_month < 0 THEN 0
                 ELSE patent_app_est_opr_month
      END patent_app_est_opr_month
    , design_open_opr_month
    , CASE WHEN (t1.applicant_num IS NOT NULL AND (patent_app_num_tf + patent_reg_num_tf + utility_reg_num_tf + utility_app_num_tf + design_reg_num_tf + design_app_num_tf + trademark_reg_num_tf + trademark_app_num_tf + (COALESCE(t2.cprgt_cnt,0) >= 1)::int > 0)) THEN 1           
                 ELSE 0
     END rights_active_tf
    , (quarter_patent_app_cnt > 0)::INT quarter_patent_app_tf
    , (quarter_patent_reg_cnt > 0)::INT quarter_patent_reg_tf
    , quarter_patent_app_cnt
    , quarter_patent_reg_cnt
    , (quarter_utility_app_cnt > 0)::INT quarter_utility_app_tf
    , (quarter_utility_reg_cnt > 0)::INT quarter_utility_reg_tf
    , quarter_utility_app_cnt
    , quarter_utility_reg_cnt
    , (quarter_design_app_cnt > 0)::INT quarter_design_app_tf
    , (quarter_design_reg_cnt > 0)::INT quarter_design_reg_tf
    , quarter_design_app_cnt
    , quarter_design_reg_cnt
    , (quarter_trademark_app_cnt > 0)::INT quarter_trademark_app_tf
    , (quarter_trademark_reg_cnt > 0)::INT quarter_trademark_reg_tf
    , quarter_trademark_app_cnt
    , quarter_trademark_reg_cnt
    , t2.cprgt_cnt
    , t2.quarter_cprgt_cnt
    , t2.copyright_opr_month
    , t2.copyright_class
    FROM rst t0
    LEFT JOIN unv_rights t1 ON t0.id_seq = t1.id_seq
    LEFT JOIN copyright as t2 
    on t0.seq = t2.seq and t0.id_seq = t2.id_seq and t0.base_ym = t2.base_ym 
	WHERE t0.id_seq IS NOT NULL;
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_ipr1.parquet'), index=False)


def unv_company_ipr2(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""
    WITH design AS(
    SELECT distinct t0.id_seq,t0.base_ym
    , count(t1.design_reg_date) as design_reg_cnt
    , count(t1.design_reg_date) filter (where t1.application_status = '등록') as design_reg_main_cnt 
    FROM pulse.{frame_name} as t0, unv_design t1 
    where t0.id_seq = t1.id_seq and t0.base_ym >= t1.design_reg_date
    group by t0.seq,t0.id_seq,t0.base_ym
    )


    , patent AS(
    SELECT distinct  t0.id_seq,t0.base_ym
    , count(t1.patent_reg_date) as patent_reg_cnt
    , count(t1.patent_reg_date) filter (where t1.register_status = '등록') as patent_reg_main_cnt 
    FROM pulse.{frame_name} as t0, unv_patent t1 
    where t0.id_seq = t1.id_seq and t0.base_ym >= t1.patent_reg_date
    group by t0.seq,t0.id_seq,t0.base_ym
    )
    , trademark AS(
    SELECT distinct t0.id_seq,t0.base_ym
    , count(t1.trademark_reg_date) as trademark_reg_cnt
    , count(t1.trademark_reg_date) filter (where t1.application_status = '등록') as trademark_reg_main_cnt 
    FROM pulse.{frame_name} as t0, unv_trademark t1 
    where t0.id_seq = t1.id_seq and t0.base_ym >= t1.trademark_reg_date
    group by t0.seq,t0.id_seq,t0.base_ym
    )
    , utility AS(
    SELECT distinct t0.id_seq,t0.base_ym
    , count(t1.utility_reg_date) as utility_reg_cnt
    , count(t1.utility_reg_date) filter (where t1.register_status = '등록') as utility_reg_main_cnt 
    FROM pulse.{frame_name} as t0, unv_utility t1 
    where t0.id_seq = t1.id_seq and t0.base_ym >= t1.utility_reg_date
    group by t0.seq,t0.id_seq,t0.base_ym
    )

    , rights AS(
    SELECT id_seq
    , (patent_cnt + utility_cnt + trademark_cnt + cprgt_cnt + design_cnt + patent_reg_cnt + utility_reg_cnt + trademark_reg_cnt + design_reg_cnt) AS sum_cnt
    FROM unv_rights
    WHERE applicant_num IS NOT NULL
    )

    SELECT t0.seq
    , t0.id_seq
    , t0.base_ym
    , t0.default_tf
    , CASE WHEN t3.patent_reg_cnt !=0 THEN t3.patent_reg_main_cnt::numeric / t3.patent_reg_cnt::numeric 
           ELSE NULL
      END patent_maintain_rate
    , CASE WHEN t1.design_reg_cnt !=0 THEN t1.design_reg_main_cnt::numeric / t1.design_reg_cnt::numeric 
           ELSE NULL
      END design_maintain_rate
    , CASE WHEN t5.trademark_reg_cnt !=0 THEN t5.trademark_reg_main_cnt::numeric / t5.trademark_reg_cnt::numeric 
           ELSE NULL
      END trademark_maintain_rate
    , CASE WHEN t6.utility_reg_cnt !=0 THEN t6.utility_reg_main_cnt::numeric / t6.utility_reg_cnt::numeric 
           ELSE NULL
      END utility_maintain_rate
    FROM pulse.{frame_name} t0
    LEFT JOIN design t1 ON t0.id_seq = t1.id_seq AND t0.base_ym = t1.base_ym
    LEFT JOIN patent t3 ON t0.id_seq = t3.id_seq AND t0.base_ym = t3.base_ym
    LEFT JOIN rights t4 ON t0.id_seq = t4.id_seq
    LEFT JOIN trademark t5 ON t0.id_seq = t5.id_seq AND t0.base_ym = t5.base_ym
    LEFT JOIN utility t6 ON t0.id_seq = t6.id_seq AND t0.base_ym = t6.base_ym
    WHERE t0.id_seq IS NOT NULL

    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_ipr2.parquet'), index=False)


def unv_company_disclosure(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""
    WITH disc AS ( 
        SELECT t0.id_seq,
               t0.disc_date, 
                     (t0.disc_document_title ~ '(부도|은행거래정지|상장폐지|조업중단|자본잠식|매출액미만|투자경고|해산|파산|회생절차|횡령|배임|가장난입)')::int as critical_tf,
                     (t0.disc_document_title ~ '(투자유의종목|거래량증가율상위종목|공매도과열종목|관리종목|단기과열종목|매매거래정지|벌금|과징금|행정조치|사채|대출원리금미지급|불성실공시|손상차손|투자위험|투자주의|재해발생|회전율상위|영업정비|회계처리기준위반)')::int as risky_tf
                     from unv_disclosure as t0
                     where (t0.disc_document_title ~ '(소송)')::int = 0
    
    
                     )
    ,disc_calc as (
    
    select t0.id_seq,t1.base_ym,sum(critical_tf) as disclosure_critical_cnt,
    sum(critical_tf) filter (where t0.disc_date >= (t1.base_ym - '3 mon'::interval)::date) as disclosure_critical_3mon_cnt,
    sum(critical_tf) filter (where t0.disc_date >= (t1.base_ym - '1 mon'::interval)::date) as disclosure_critical_1mon_cnt,
    pulse.date_diff_month(t1.base_ym,max(t0.disc_date) filter (where t0.critical_tf = 1)) as disclosure_critical_month,
    sum(risky_tf) as disclosure_risky_cnt,
    sum(risky_tf) filter (where t0.disc_date >= (t1.base_ym - '3 mon'::interval)::date) as disclosure_risky_3mon_cnt,
    sum(risky_tf) filter (where t0.disc_date >= (t1.base_ym - '1 mon'::interval)::date) as disclosure_risky_1mon_cnt,
    pulse.date_diff_month(t1.base_ym,max(t0.disc_date) filter (where t0.risky_tf = 1)) as disclosure_risky_month
    from disc as t0, pulse.{frame_name} as t1 where t0.id_seq = t1.id_seq and t0.disc_date <= t1.base_ym
    group by t0.id_seq,t1.base_ym
    )
    
    
    select t0.seq
    , t0.id_seq
    , t0.default_tf
    , t0.base_ym
		, coalesce(t2.disclosure_critical_cnt,0) as disclosure_critical_cnt
		, coalesce(t2.disclosure_critical_3mon_cnt,0) as disclosure_critical_3mon_cnt
		, coalesce(t2.disclosure_critical_1mon_cnt,0) as disclosure_critical_1mon_cnt
		, t2.disclosure_critical_month as disclosure_critical_month
		, coalesce(t2.disclosure_risky_cnt,0) as disclosure_risky_cnt
		, coalesce(t2.disclosure_risky_3mon_cnt,0) as disclosure_risky_3mon_cnt
		, coalesce(t2.disclosure_risky_1mon_cnt,0) as disclosure_risky_1mon_cnt
		, t2.disclosure_risky_month as disclosure_risky_month
		from pulse.{frame_name} as t0
		left join disc_calc as t2 on t0.id_seq = t2.id_seq and t0.base_ym = t2.base_ym
    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_disclosure.parquet'), index=False)


def unv_company_rnd_ntis(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f"""
    WITH rnd_addseq AS ( 
       SELECT id_seq, rnd_num, DENSE_RANK ( ) OVER ( ORDER BY id_seq, project_name, rnd_total_start_date,rnd_total_end_date ) AS rnd_prj_seq FROM unv_ntis_rnd ), -- 기업별 계속과제의 공통일련번호를 부여하기 위한 작업
    rnd_base AS (
        SELECT
            t0.rnd_prj_seq,
            t2.seq,
            t2.base_ym,
            t2.default_tf,
            t1.id_seq,
            t1.rnd_num,
            t1.project_name,
            (case when
            t1.rnd_start_date >= t1.rnd_end_date then t1.rnd_end_date -- rnd_start_date > rnd_end_date 시점이 다른경우 바꾸어 계산
            else t1.rnd_start_date end) as rnd_start_date,
            (case when
            t1.rnd_start_date >= t1.rnd_end_date then t1.rnd_start_date
            else t1.rnd_end_date end) as rnd_end_date,
            t1.rnd_researchers_m_cnt,
            t1.rnd_researchers_w_cnt,
            t1.rnd_dev_phases,
            t1.rnd_total_start_date,
            t1.rnd_total_end_date,
            t1.rnd_total_period,
            t1.rnd_agency,
            t1.rnd_prj_gov_bgt,
            t1.rnd_prj_total_bgt,
            SUM(abs(t1.rnd_end_date - t1.rnd_start_date) + 1) OVER ( PARTITION BY t2.seq, t1.id_seq, t2.base_ym, t0.rnd_prj_seq) - ( t1.rnd_total_end_date - t1.rnd_total_start_date + 1) AS rnd_prj_prorate,
            MIN ( t1.rnd_start_date ) OVER ( PARTITION BY t1.id_seq, t2.base_ym, t0.rnd_prj_seq ) AS min_rnd_start_date 
        FROM
            rnd_addseq AS t0
            INNER JOIN unv_ntis_rnd AS t1 ON t0.id_seq = t1.id_seq 
            AND t0.rnd_num = t1.rnd_num
            INNER JOIN pulse.{frame_name} AS t2 ON t1.id_seq = t2.id_seq 
            AND t1.rnd_start_date <= t2.base_ym 
        WHERE
            t1.rnd_total_end_date <= '2100-01-01' :: DATE 		 -- rnd_total_end_cnt가 9999-12-31로 들어오는 케이스를 방지하기 위함
        
        ),
        rnd_base_calc AS (
        SELECT
            seq,
            id_seq,
            base_ym,
            default_tf,
            rnd_prj_seq,
            MAX ( rnd_total_end_date ) - MIN ( rnd_total_start_date ) AS prj_size 
        FROM
            rnd_base 
        GROUP BY
            seq,
            id_seq,
            base_ym,
            default_tf,
            rnd_prj_seq 
        ),
        rst AS (
        SELECT
            seq,
            id_seq,
            base_ym,
            default_tf,
            COUNT ( DISTINCT rnd_prj_seq ) FILTER ( WHERE base_ym <= rnd_end_date ) AS rnd_ing_cnt,
            COUNT ( DISTINCT rnd_prj_seq ) AS rnd_seq_cnt,
            ( COUNT ( DISTINCT rnd_prj_seq ) > 0 ) :: INT AS rnd_seq_tf,
            GREATEST ( pulse.DATE_DIFF_MONTH ( base_ym, MAX ( rnd_end_date ) ), 0 ) AS rnd_end_date_opr_month -- rnd를 진행중일 경우 0,
            ,( REGEXP_MATCH ( string_agg ( DISTINCT rnd_agency, ',' ), '(중소기업기술정보진흥원|한국산업기술진흥원|한국산업기술평가관리원)' ) IS NOT NULL ) :: INT rnd_agency_gov_tf -- 정부기관의 정의 확인 필요
            ,
            SUM ( rnd_prj_total_bgt ) AS rnd_project_amount,
            COUNT ( DISTINCT rnd_prj_seq ) FILTER ( WHERE base_ym >= rnd_total_end_date ) AS rnd_fin_cnt,
        CASE
                WHEN COUNT ( DISTINCT rnd_prj_seq ) FILTER ( WHERE base_ym >= rnd_total_end_date ) = 0 THEN
                NULL ELSE SUM ( ( rnd_end_date - rnd_start_date +1) :: NUMERIC / ( rnd_total_end_date - rnd_total_start_date +1) ) FILTER ( WHERE base_ym >= rnd_total_end_date ) / COUNT ( DISTINCT rnd_prj_seq ) FILTER ( WHERE base_ym >= rnd_total_end_date ) 
            END AS rnd_avg_prog_rate,
            COUNT ( DISTINCT rnd_prj_seq ) FILTER ( WHERE base_ym >= rnd_total_end_date AND ABS ( rnd_prj_prorate ) = 0 ) AS rnd_complete_cnt,
            SUM (greatest(rnd_total_end_date - rnd_end_date,0)) FILTER ( WHERE base_ym <= rnd_end_date ) AS rnd_remain_date 
            ,
            ( SUM (greatest(rnd_total_end_date - rnd_end_date,0) / ( rnd_end_date - rnd_start_date ) * rnd_prj_total_bgt ) FILTER ( WHERE base_ym <= rnd_end_date ) ) AS rnd_expected_bgt
            , COUNT ( DISTINCT rnd_prj_seq ) FILTER ( WHERE rnd_start_date = min_rnd_start_date AND base_ym <= rnd_end_date ) AS rnd_new_cnt
            , COUNT ( * ) AS rnd_total_cnt 
            , AVG ( rnd_prj_total_bgt / ( rnd_end_date - rnd_start_date ) ) FILTER ( WHERE base_ym <= rnd_end_date ) AS rnd_avg_bgt 
            , COUNT ( DISTINCT rnd_dev_phases ) AS rnd_dev_phases_cnt
            , COUNT ( rnd_dev_phases ) FILTER ( WHERE rnd_dev_phases = '개발연구' ) AS rnd_dev_phases_dev_cnt
            , COUNT ( rnd_dev_phases ) FILTER ( WHERE rnd_dev_phases = '기타' ) AS rnd_dev_phases_etc_cnt
            , COUNT ( rnd_dev_phases ) FILTER ( WHERE rnd_dev_phases = '응용연구' ) AS rnd_dev_phases_applic_cnt
            , COUNT ( rnd_dev_phases ) FILTER ( WHERE rnd_dev_phases = '기초연구' ) AS rnd_dev_phases_basis_cnt
            , AVG ( rnd_researchers_w_cnt + rnd_researchers_m_cnt ) FILTER ( WHERE rnd_end_date >= base_ym ) AS rnd_researcher_cnt
            , AVG ( rnd_researchers_w_cnt + rnd_researchers_m_cnt ) FILTER ( WHERE rnd_end_date < base_ym ) AS rnd_rec_researcher_cnt
            , AVG((rnd_prj_total_bgt)::NUMERIC/(case when rnd_researchers_w_cnt +  rnd_researchers_m_cnt = 0 then null 
                                                else rnd_researchers_w_cnt +  rnd_researchers_m_cnt end)) as rnd_bgt_per_researchers
        FROM
            rnd_base 
        GROUP BY
            seq,
            id_seq,
            base_ym,
            default_tf 
        )
        SELECT
        t0.seq,
        t0.id_seq,
        t0.base_ym,
        t0.default_tf,
        rst.rnd_ing_cnt,
        rst.rnd_seq_cnt,
        rst.rnd_seq_tf,
        rst.rnd_end_date_opr_month,
        rst.rnd_agency_gov_tf,
        rst.rnd_project_amount,
        rst.rnd_fin_cnt,
        rst.rnd_avg_prog_rate,
        rst.rnd_complete_cnt,
        rst.rnd_remain_date,
        rst.rnd_expected_bgt,
        rst.rnd_new_cnt,
        rst.rnd_total_cnt,
        rst.rnd_avg_bgt,
        t1.rnd_avg_interval,
        rst.rnd_dev_phases_cnt,
        rst.rnd_dev_phases_dev_cnt,
        rst.rnd_dev_phases_etc_cnt,
        rst.rnd_dev_phases_applic_cnt,
        rst.rnd_dev_phases_basis_cnt,
        rst.rnd_researcher_cnt,
        rst.rnd_rec_researcher_cnt,
        rst.rnd_bgt_per_researchers
    FROM pulse.{frame_name} as t0
        LEFT JOIN rst
        ON t0.seq = rst.seq and t0.id_seq = rst.id_seq and  t0.base_ym = rst.base_ym
        LEFT JOIN ( SELECT id_seq, base_ym, AVG ( prj_size ) AS rnd_avg_interval FROM rnd_base_calc GROUP BY id_seq, base_ym ) AS t1 
        ON rst.id_seq = t1.id_seq AND rst.base_ym = t1.base_ym
        ;

    """

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_rnd_ntis.parquet'), index=False)

def unv_company_g2b_bid(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f'''
    with base as (
    select t0.seq,t0.id_seq, t0.base_ym,t0.default_tf, 
    sum(t1.bid_prc_cnt) as bid_opn_prc_cnt, 
    avg(t1.bid_prc_avg_amt)::decimal(100,3) as bid_opn_prc_avg_amt, 
    sum(t1.bid_prc_rsn_cnt) as bid_opn_rsn_cnt, 
    sum(t1.fin_sucsf_tf_cnt) as  opn_fin_sucsf_cnt,
    min(pulse.date_diff_month(t0.base_ym, TO_DATE(CAST(t1.bid_ym AS TEXT) || '01', 'YYYYMMDD')::DATE)) as  bid_opn_prc_opr_month
    from pulse.{frame_name} as t0
    inner join unv_g2b_opn_scs_bid as t1
    on t0.id_seq = t1.id_seq and TO_DATE(CAST(t1.bid_ym AS TEXT) || '01', 'YYYYMMDD')::DATE between t0.base_ym - '3 years 1 month'::interval and t0.base_ym - '1 month'::interval
    group by t0.seq,t0.id_seq, t0.base_ym, t0.default_tf
    )
    select
    seq
    , id_seq
    , base_ym
    , default_tf
    , bid_opn_prc_cnt
    , bid_opn_rsn_cnt
    , bid_opn_prc_avg_amt
    , opn_fin_sucsf_cnt
    , bid_opn_prc_opr_month
    , base.opn_fin_sucsf_cnt::float / base.bid_opn_prc_cnt as bid_pass_rate
    , base.bid_opn_rsn_cnt::float / base.bid_opn_prc_cnt as bid_rsn_rate
     from base;'''

    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_g2b_bid.parquet'), index=False)



def unv_company_g2b_cntrct(db_connection, frame_name, store_dir):
    cur = db_connection.cursor()

    query = f'''
    with base_cntrct as (
    select t0.seq, 
    t0.id_seq, 
    t0.base_ym,
    t0.default_tf,
    t1.cntrct_no,
    t1.unty_cntrct_no,
    t1.cntrct_ord, 
    t1.bsns_div_nm, 
    t1.cntrct_cncls_sttus_nm, 
    t1.cntrct_cncls_mthd_nm, 
    t1.lngtrm_ctnu_div_nm, 
    t1.cntrct_cncls_date,
    t1.cntrct_amt, 
    t1.ttal_cntrct_amt
    from pulse.{frame_name} as t0
    inner join unv_g2b_cntrct_info as t1
    on t0.id_seq = t1.id_seq and (t0.base_ym - '1 month'::interval) >= t1.cntrct_cncls_date
    )
    select seq,
    id_seq,
    base_ym,
    default_tf,
    count(distinct cntrct_no) as cntrct_cnt,
    count(cntrct_no) as cntrct_total_cnt,
    sum(cntrct_amt) as cntrct_total_amt,
    pulse.date_diff_month(base_ym, max(cntrct_cncls_date)) as min_cntrct_cncls_opr_month,
    count(distinct cntrct_no) filter (where bsns_div_nm = '공사') as cntrct_construction_cnt,
    count(distinct cntrct_no) filter (where bsns_div_nm = '물품') as cntrct_product_cnt,
    count(distinct cntrct_no) filter (where bsns_div_nm = '비축') as cntrct_reserve_cnt,
    count(distinct cntrct_no) filter (where bsns_div_nm = '외자') as cntrct_foreign_cnt,
    count(distinct cntrct_no) filter (where bsns_div_nm = '용역') as cntrct_service_cnt
    from base_cntrct
    where base_ym <= cntrct_cncls_date + '3 years'::interval
    group by seq,id_seq, base_ym, default_tf;'''
    cur.execute(query)
    dfs = pd.DataFrame(cur.fetchall(), columns=[x.name for x in cur.description])
    cur.close()
    dfs.to_parquet(os.path.join(store_dir, 'unv_company_g2b_cntrct.parquet'), index=False)

def create_model_comprehensive(store_dir, total_cnt_del_lst=[]):
    sig_parquet_files = os.listdir(store_dir)
    label_tf = 'default_tf'

    df_original = pd.read_csv(os.path.join(store_dir, sig_parquet_files[0])).drop_duplicates('seq').loc[:, :label_tf]
    df_total_temp = df_original.copy()
    # 식별변수 추출
    on_list1 = list(df_original.columns)
    for file_path in tqdm(sig_parquet_files):
        if 'total_cnt' not in file_path:
            df_pq = pd.read_csv(os.path.join(store_dir, file_path)).drop_duplicates('seq')
            df_original = pd.merge(df_original, df_pq, on=on_list1, how='left')
        else:
            df_pq = pd.read_csv(os.path.join(store_dir, file_path))
            df_total_temp = pd.merge(df_total_temp, df_pq, on=on_list1, how='left')

    df_total_temp.drop(columns=total_cnt_del_lst, inplace=True)
    df_total_temp['total_cnt'] = df_total_temp.loc[:, label_tf:].iloc[:, 1:].sum(axis=1)
    df_total_temp['total_cnt_avg_tf'] = 0
    df_total_temp.loc[df_total_temp['total_cnt'] > df_total_temp['total_cnt'].mean(), 'total_cnt_avg_tf'] = 1
    df_total_temp.loc[df_total_temp['total_cnt'] <= df_total_temp['total_cnt'].mean(), 'total_cnt_avg_tf'] = 0
    df_original = pd.merge(df_original, df_total_temp[on_list1 + ['total_cnt', 'total_cnt_avg_tf']], 'left',
                           on=on_list1)
    return df_original


def make_parquet_files_modeling(modeling_frame_nm, modeling_nps_nm, directory, fitting_date: str = None, connection_url = None):
    #connection 정의
    if connection_url is None:
        connection_url = navicat_ops_postgresql_url
    db_connection = psycopg2.connect(connection_url)

    if os.path.exists(directory) == False:
        os.mkdir(directory)
    # fitting_date가 입력되면 해당 fitting_date를 base_ym으로 하는 antock_frame 생성
    if fitting_date != None:
        create_antock_frame(db_connection, modeling_frame_nm, fitting_date)

    ####### nps파일 생성(항시 최신상태로)
    nps_info = pd.read_sql(f'''select * from information_schema.tables where table_name = '{modeling_nps_nm}' 
    and table_schema = 'pulse' ''',con = connection_url)
    if len(nps_info) == 0:
        create_antock_nps(db_connection,modeling_frame_nm, modeling_nps_nm)
    else:
        max_nps_date = pd.read_sql('''select max(manpower_date) as max_manpower from unv_manpower''',
                                   con = connection_url).iloc[0,0]
        modeling_nps_date = pd.read_sql(f'''select max(ymd) as max_ymd from pulse.{modeling_nps_nm}''',
                                   con = connection_url).iloc[0,0]
        if max_nps_date != modeling_nps_date:
            create_antock_nps(db_connection, modeling_frame_nm, modeling_nps_nm)

    # 쿼리 함수 목록
    query_fun_lst = [unv_company_fn_part, unv_company_man1, unv_company_investment, unv_company_man2,
                     unv_company_certification_modified,
                     unv_company_man3, unv_company_man4, unv_company_man5, unv_company_man6, unv_company_man7,
                     unv_company_man8,
                     unv_company_man9, unv_company_man10, unv_company_g2b_modified, unv_company_introduction,
                     unv_company_ipr, unv_company_articles,
                     unv_company_certification_est_opr_month1, unv_company_certification_est_opr_month2,
                     unv_company_ipr2, unv_company_bi_crowdnet,
                     unv_company_total_cnt1, unv_company_total_cnt2, unv_company_total_cnt4,
                     unv_company_total_cnt3_1, unv_company_total_cnt3_2, unv_company_disclosure,
                     unv_company_rnd_ntis, unv_company_g2b_bid, unv_company_g2b_cntrct]


    # 순차적으로 실행 후 저장
    for funcs in tqdm(query_fun_lst):
        time.sleep(3)
        if 'nps_name' in inspect.signature(funcs).parameters.keys():
            funcs(db_connection, modeling_frame_nm, modeling_nps_nm, directory)
        else:
            funcs(db_connection, modeling_frame_nm, directory)

    db_connection.close()



if __name__ == '__main__':
    excute_query('''drop table if exists pulse.woori_frame_2504_nps''', navicat_ops_postgresql_url)
    make_parquet_files_modeling(modeling_frame_nm = 'woori_frame_2024_new', modeling_nps_nm = 'woori_frame_2504_nps',
                                directory = r'C:\Users\user\Desktop\새 폴더\woori_frame_2024_new_2506')

