# Tools and credentials a rewriter might slip in. The posting's own keywords are added for each run.
SKILL_TERMS = tuple(
    term.strip()
    for term in """
    python, java, javascript, typescript, golang, go, rust, kotlin, swift, scala, ruby, php, c++, c#, matlab, sql,
    nosql, mysql, postgresql, mongodb, redis, cassandra, dynamodb, oracle, snowflake, databricks, bigquery, redshift,
    elasticsearch, opensearch, kafka, rabbitmq, spark, hadoop, airflow, dbt, tableau, looker, power bi, qlik, pandas,
    numpy, scikit-learn, pytorch, tensorflow, keras, langchain, langgraph, llm, rag, machine learning, deep learning,
    computer vision, nlp, react, angular, vue, next.js, node.js, express, django, flask, fastapi, spring boot, .net,
    graphql, grpc, docker, kubernetes, helm, terraform, ansible, jenkins, github actions, gitlab, aws, azure, gcp,
    lambda, ecs, eks, s3, ec2, cloudformation, linux, bash, git, jira, confluence, agile, scrum, kanban, ci/cd, devops,
    microservices, figma, photoshop, illustrator, autocad, solidworks, revit, catia, ansys, plc, salesforce, hubspot,
    sap, quickbooks, xero, netsuite, sharepoint, servicenow, zendesk, google analytics, seo, cpa, cfa, pmp, p.eng, eit,
    cissp, itil, six sigma, red seal, whmis, first aid, forklift, bilingual, french, mandarin, cantonese, spanish
    """.split(",")
)
