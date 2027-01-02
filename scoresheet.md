# NewsBench score sheet

| model | harness | region | overall | cased | chrF | bowF1 | gap | miss | dup | novel | $/100pg | n |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| npo016-doclayout-glm | newspaper-ocr | DocLayout | 0.990 | 0.972 | 0.993 | 0.992 | 0.002 | 1.6% | 0.4% | 0.5% | 0.00 | 19 |
| npo016-y8m-best-glm | newspaper-ocr | YOLOv8m | 0.987 | 0.969 | 0.994 | 0.991 | 0.004 | 1.5% | 0.6% | 0.7% | 0.00 | 19 |
| npo016-as-best-glm | newspaper-ocr | AS-YOLO | 0.984 | 0.967 | 0.993 | 0.989 | 0.005 | 1.7% | 0.8% | 0.9% | 0.00 | 19 |
| run-y8m-rules-glm | newspaper-ocr | YOLOv8m | 0.980 | 0.962 | 0.992 | 0.988 | 0.007 | 1.6% | 1.0% | 0.8% | 0.00 | 19 |
| npo016-as-glm | newspaper-ocr | AS-YOLO | 0.980 | 0.963 | 0.988 | 0.986 | 0.006 | 2.1% | 0.8% | 0.9% | 0.00 | 19 |
| run-as-rules-glm | newspaper-ocr | AS-YOLO | 0.972 | 0.954 | 0.990 | 0.983 | 0.011 | 1.7% | 1.5% | 1.1% | 0.00 | 19 |
| qwen-plain-samebox | page_boxes.py | Same boxes | 0.971 | 0.951 | 0.980 | 0.981 | 0.010 | 2.6% | 0.5% | 0.8% | 0.00 | 19 |
| glm-ocr-samebox | page_boxes.py | Same boxes | 0.971 | 0.953 | 0.979 | 0.982 | 0.011 | 2.8% | 0.4% | 0.6% | 0.00 | 19 |
| dots-mocr-samebox | page_boxes.py | Same boxes | 0.970 | 0.953 | 0.978 | 0.980 | 0.010 | 2.7% | 0.6% | 0.8% | 0.00 | 19 |
| human-volunteer-v1 | human | none | 0.970 | 0.970 | 0.973 | 0.976 | 0.006 | 7.5% | 0.2% | 0.3% | 0.00 | 19 |
| olmocr-samebox | page_boxes.py | Same boxes | 0.969 | 0.952 | 0.979 | 0.982 | 0.013 | 2.6% | 0.6% | 0.5% | 0.00 | 19 |
| run-as-plain-glm | newspaper-ocr | AS-YOLO | 0.965 | 0.947 | 0.986 | 0.978 | 0.013 | 2.0% | 1.8% | 1.1% | 0.00 | 19 |
| surya-page-samebox | page_boxes.py | Same boxes | 0.965 | 0.946 | 0.978 | 0.977 | 0.012 | 2.7% | 1.0% | 1.2% | 0.00 | 19 |
| mineru-samebox | page_boxes.py | Same boxes | 0.964 | 0.929 | 0.977 | 0.969 | 0.005 | 2.7% | 1.7% | 2.0% | 0.00 | 19 |
| lightonocr-samebox | page_boxes.py | Same boxes | 0.963 | 0.945 | 0.980 | 0.979 | 0.016 | 2.5% | 0.7% | 0.9% | 0.00 | 19 |
| run-y8m-plain-glm | newspaper-ocr | YOLOv8m | 0.954 | 0.936 | 0.985 | 0.974 | 0.021 | 1.9% | 2.9% | 0.8% | 0.00 | 19 |
| paddleocr-vl-samebox | page_boxes.py | Same boxes | 0.950 | 0.935 | 0.971 | 0.977 | 0.027 | 3.9% | 0.5% | 0.9% | 0.00 | 19 |
| tesseract-samebox | page_boxes.py | Same boxes | 0.940 | 0.919 | 0.943 | 0.921 | -0.019 | 9.7% | 0.8% | 7.8% | 0.00 | 19 |
| progmag-ppdoc-glm-repair | progmag-ocr | PaddleX | 0.937 | 0.920 | 0.960 | 0.969 | 0.032 | 4.6% | 0.5% | 0.7% | 0.00 | 19 |
| deepseek-v4.1-flash | newspaper-ocr | PaddleX | 0.934 | 0.917 | 0.956 | 0.966 | 0.032 | 4.7% | 0.5% | 0.7% | 2.73 | 19 |
| gemini-3.5-flash-lite | newspaper-ocr | PaddleX | 0.934 | 0.917 | 0.957 | 0.965 | 0.031 | 4.7% | 0.6% | 0.9% | 3.41 | 19 |
| gpt-5.6-luna | newspaper-ocr | PaddleX | 0.933 | 0.915 | 0.956 | 0.964 | 0.031 | 4.8% | 0.8% | 0.9% | 0.00 | 19 |
| lib-chunk | newspaper-ocr | PaddleX | 0.933 | 0.916 | 0.954 | 0.966 | 0.033 | 5.3% | 0.4% | 0.6% | 0.00 | 19 |
| paddlex-glm | newspaper-ocr | PaddleX | 0.933 | 0.916 | 0.954 | 0.966 | 0.033 | 5.3% | 0.4% | 0.6% | 0.00 | 19 |
| res-glm-base | newspaper-ocr | PaddleX | 0.933 | 0.916 | 0.954 | 0.966 | 0.033 | 5.3% | 0.4% | 0.6% | 0.00 | 19 |
| lib-paddlex-glm | newspaper-ocr | PaddleX | 0.933 | 0.916 | 0.954 | 0.966 | 0.033 | 5.3% | 0.4% | 0.6% | 0.00 | 19 |
| glm-5.3-flash | newspaper-ocr | PaddleX | 0.931 | 0.916 | 0.956 | 0.964 | 0.033 | 4.8% | 0.7% | 0.9% | 0.69 | 19 |
| ll-doclayout-pvl | newspaper-ocr | DocLayout | 0.930 | 0.910 | 0.979 | 0.966 | 0.036 | 2.7% | 5.4% | 1.3% | 0.00 | 19 |
| lib-fallback | newspaper-ocr | PaddleX | 0.930 | 0.913 | 0.953 | 0.965 | 0.035 | 5.3% | 0.5% | 0.6% | 0.00 | 19 |
| mistral-small-2603 | newspaper-ocr | PaddleX | 0.928 | 0.910 | 0.952 | 0.956 | 0.028 | 5.4% | 1.1% | 1.4% | 0.71 | 19 |
| paddlex-glm-repair | newspaper-ocr | PaddleX | 0.925 | 0.909 | 0.950 | 0.962 | 0.037 | 5.8% | 0.6% | 0.6% | 0.00 | 19 |
| lib-repair | newspaper-ocr | PaddleX | 0.922 | 0.906 | 0.947 | 0.960 | 0.038 | 6.0% | 0.5% | 0.7% | 0.00 | 19 |
| glm-ocr | newspaper-ocr | DocLayout | 0.921 | 0.903 | 0.979 | 0.966 | 0.045 | 1.9% | 6.2% | 0.9% | 0.00 | 19 |
| ll-doclayout-tess | newspaper-ocr | DocLayout | 0.921 | 0.896 | 0.953 | 0.923 | 0.002 | 8.4% | 1.0% | 8.4% | 0.00 | 19 |
| qwen3.8-flash | newspaper-ocr | PaddleX | 0.921 | 0.905 | 0.946 | 0.960 | 0.039 | 6.1% | 0.5% | 0.7% | 0.81 | 19 |
| progmag-ppdoc-tesseract | progmag-ocr | PaddleX | 0.918 | 0.898 | 0.929 | 0.911 | -0.007 | 10.8% | 0.8% | 7.9% | 0.00 | 19 |
| ll-wholepage-mineru | newspaper-ocr | none | 0.914 | 0.897 | 0.966 | 0.957 | 0.043 | 5.3% | 4.4% | 7.7% | 0.00 | 19 |
| mistral-small-2603 | newspaper-ocr | DocLayout | 0.910 | 0.888 | 0.976 | 0.956 | 0.046 | 2.2% | 7.1% | 1.8% | 0.82 | 19 |
| claude-haiku-4.5 | newspaper-ocr | PaddleX | 0.908 | 0.891 | 0.948 | 0.947 | 0.040 | 6.0% | 1.5% | 2.2% | 5.60 | 19 |
| ll-doclayout-glm | newspaper-ocr | DocLayout | 0.907 | 0.889 | 0.978 | 0.963 | 0.056 | 1.7% | 7.4% | 0.9% | 0.00 | 19 |
| gpt-5.6-luna | newspaper-ocr | DocLayout | 0.905 | 0.886 | 0.977 | 0.958 | 0.052 | 1.7% | 8.8% | 1.5% | 0.00 | 19 |
| gpt-6-luna | newspaper-ocr | DocLayout | 0.905 | 0.887 | 0.978 | 0.959 | 0.054 | 1.6% | 8.3% | 1.5% | 0.00 | 19 |
| paddlex-tesseract | newspaper-ocr | PaddleX | 0.905 | 0.884 | 0.921 | 0.901 | -0.004 | 11.5% | 0.8% | 8.3% | 0.00 | 19 |
| res-tess-base | newspaper-ocr | PaddleX | 0.905 | 0.884 | 0.921 | 0.901 | -0.004 | 11.5% | 0.8% | 8.3% | 0.00 | 19 |
| gpt-5.6-luna-openai | newspaper-ocr | DocLayout | 0.900 | 0.881 | 0.977 | 0.957 | 0.057 | 1.6% | 9.0% | 1.6% | 0.00 | 19 |
| chandra-samebox | page_boxes.py | Same boxes | 0.899 | 0.883 | 0.968 | 0.956 | 0.057 | 2.6% | 6.0% | 1.2% | 0.00 | 19 |
| gemini-3.5-flash-lite | newspaper-ocr | DocLayout | 0.894 | 0.876 | 0.977 | 0.957 | 0.063 | 1.6% | 9.0% | 1.7% | 2.41 | 19 |
| deepseek-v4.1-flash | newspaper-ocr | DocLayout | 0.891 | 0.872 | 0.977 | 0.956 | 0.065 | 1.4% | 8.9% | 1.7% | 3.47 | 19 |
| gemini-3.5-flash-lite-residual | newspaper-ocr | PaddleX | 0.889 | 0.871 | 0.974 | 0.956 | 0.068 | 2.2% | 7.5% | 1.6% | 4.51 | 19 |
| glm-5.3-flash | newspaper-ocr | DocLayout | 0.884 | 0.866 | 0.974 | 0.952 | 0.067 | 1.6% | 8.6% | 2.1% | 0.76 | 19 |
| glm-ocr-residual | newspaper-ocr | PaddleX | 0.883 | 0.865 | 0.971 | 0.958 | 0.075 | 2.8% | 7.3% | 1.1% | 0.00 | 19 |
| gemma-3-27b-it | newspaper-ocr | PaddleX | 0.881 | 0.863 | 0.930 | 0.935 | 0.053 | 8.1% | 1.5% | 2.4% | 0.33 | 19 |
| chandra2 | chandra-ocr | none | 0.874 | 0.859 | 0.894 | 0.903 | 0.029 | 23.4% | 0.8% | 0.5% | 0.00 | 19 |
| gemma-3-27b-it | newspaper-ocr | DocLayout | 0.870 | 0.851 | 0.966 | 0.943 | 0.073 | 3.4% | 7.2% | 4.1% | 0.43 | 19 |
| res-tess-resid | newspaper-ocr | PaddleX | 0.865 | 0.841 | 0.943 | 0.902 | 0.038 | 8.2% | 4.9% | 10.4% | 0.00 | 19 |
| chandra2-as-boxes | chandra-ocr | AS-YOLO | 0.860 | 0.843 | 0.972 | 0.953 | 0.093 | 1.7% | 11.8% | 5.0% | 0.00 | 19 |
| ll-asyolo-pvl | newspaper-ocr | AS-YOLO | 0.795 | 0.778 | 0.924 | 0.922 | 0.127 | 11.5% | 3.1% | 2.0% | 0.00 | 19 |
| gemini-3.5-flash-lite | newspaper-ocr | none | 0.767 | 0.754 | 0.831 | 0.846 | 0.079 | 25.9% | 1.5% | 2.5% | 2.88 | 19 |
| tesseract-default | newspaper-ocr | AS-YOLO | 0.621 | 0.606 | 0.684 | 0.715 | 0.093 | 39.7% | 0.6% | 8.2% | 0.00 | 19 |
| ll-asyolo-tess | newspaper-ocr | AS-YOLO | 0.620 | 0.604 | 0.687 | 0.711 | 0.091 | 39.5% | 0.7% | 9.0% | 0.00 | 19 |
| tesseract | newspaper-ocr | none | 0.619 | 0.608 | 0.848 | 0.831 | 0.212 | 21.3% | 1.6% | 10.5% | 0.00 | 19 |
| glm-ocr-mlx | newspaper-ocr | AS-YOLO | 0.611 | 0.599 | 0.677 | 0.754 | 0.143 | 39.0% | 0.2% | 0.5% | 0.00 | 19 |
| news_combo_fast | newspaper-ocr | AS-YOLO | 0.608 | 0.595 | 0.658 | 0.705 | 0.097 | 42.9% | 0.7% | 6.3% | 0.00 | 19 |
| ll-wholepage-dots | newspaper-ocr | none | 0.557 | 0.502 | 0.823 | 0.805 | 0.248 | 26.2% | 43.4% | 4.7% | 0.00 | 19 |
| gpt-5.6-luna | newspaper-ocr | none | 0.478 | 0.466 | 0.641 | 0.686 | 0.208 | 51.1% | 2.7% | 0.7% | 0.00 | 19 |
| qwen3.8-flash | newspaper-ocr | none | 0.321 | 0.313 | 0.327 | 0.340 | 0.019 | 77.4% | 0.3% | 0.5% | 0.15 | 19 |
| lib-paddlex-glm-raw | newspaper-ocr | PaddleX | 0.289 | 0.288 | 0.950 | 0.956 | 0.666 | 5.6% | 2.3% | 0.7% | 0.00 | 19 |
| gemma-3-27b-it | newspaper-ocr | none | 0.211 | 0.206 | 0.312 | 0.326 | 0.115 | 80.9% | 1.5% | 8.3% | 0.14 | 19 |
| claude-haiku-4.5 | newspaper-ocr | none | 0.196 | 0.195 | 0.299 | 0.333 | 0.137 | 81.8% | 1.8% | 4.5% | 1.61 | 19 |
| mistral-small-2603 | newspaper-ocr | none | 0.176 | 0.172 | 0.273 | 0.313 | 0.137 | 83.7% | 1.5% | 3.2% | 0.48 | 19 |
| qwen3.8-flash | newspaper-ocr | DocLayout | 0.133 | 0.131 | 0.159 | 0.229 | 0.096 | 85.0% | 0.0% | 0.3% | 0.03 | 19 |
| ll-wholepage-ovis | newspaper-ocr | none | -0.105 | -0.089 | 0.752 | 0.497 | 0.602 | 21.3% | 105.6% | 41.6% | 0.00 | 19 |
| ll-wholepage-tele | newspaper-ocr | none | -0.217 | -0.251 | 0.174 | 0.148 | 0.364 | 86.5% | 75.9% | 21.6% | 0.00 | 19 |
| **partial runs (n < 19), not comparable** |  |  |  |  |  |  |  |  |  |  |  |  |
| ensemble-mineru-dlholes | MinerU+npo | Ensemble | 0.979 | 0.962 | 0.991 | 0.989 | 0.010 | 1.2% | 0.5% | 0.7% | 0.00 | 15 |
| ensemble-mineru-glmholes | MinerU+npo | Ensemble | 0.977 | 0.966 | 0.986 | 0.979 | 0.002 | 1.9% | 1.2% | 1.2% | 0.00 | 4 |
| dp-production-paddlex-glm | newspaper-ocr | PaddleX | 0.926 | 0.912 | 0.957 | 0.968 | 0.042 | 4.5% | 0.3% | 0.3% | 0.00 | 15 |
| dl-mineruocr | newspaper-ocr | PaddleX | 0.876 | 0.867 | 0.974 | 0.941 | 0.064 | 0.8% | 10.7% | 0.7% | 0.00 | 4 |
| grid-doclayout-tess | newspaper-ocr | DocLayout | 0.845 | 0.820 | 0.958 | 0.914 | 0.070 | 3.2% | 9.1% | 5.4% | 0.00 | 4 |
| grid-ensemble-tess | newspaper-ocr | PaddleX | 0.821 | 0.799 | 0.941 | 0.892 | 0.071 | 7.5% | 3.5% | 11.1% | 0.00 | 4 |
| ll-asyolo-glm | newspaper-ocr | AS-YOLO | 0.800 | 0.784 | 0.944 | 0.942 | 0.142 | 7.3% | 3.7% | 1.3% | 0.00 | 18 |
| grid-mineru-tess | newspaper-ocr | PaddleX | 0.796 | 0.775 | 0.921 | 0.879 | 0.083 | 10.7% | 3.0% | 11.0% | 0.00 | 4 |
