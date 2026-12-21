# Data Dictionary

| **Column** | **Description** | **Data Type** |
|---|---|---|
| contractId | Identifier of the project contract. | object |
| description | Description of the infrastructure project. | object |
| category | Main category of the project. | object |
| componentCategories | Component categories associated with the project. | object |
| status | Recorded status of the project. | object |
| budget | Recorded project budget. | float64 |
| amountPaid | Recorded amount paid. | int64 |
| progress | Recorded project progress. | float64 |
| location | Recorded project location. | object |
| contractor | Name of the project contractor. | object |
| startDate | Recorded project start date. | datetime64[ns] |
| completionDate | Recorded project completion date. | datetime64[ns] |
| infraYear | Infrastructure project year. | int64 |
| programName | Name of the associated program. | object |
| sourceOfFunds | Recorded source of project funding. | object |
| isLive | Indicates the livestream status. | bool |
| livestreamUrl | URL of the project livestream. | object |
| livestreamVideoId | Identifier of the livestream video. | object |
| livestreamDetectedAt | Recorded livestream detection date or time. | datetime64[ns, UTC] |
| latitude | Geographic latitude of the project. | float64 |
| longitude | Geographic longitude of the project. | float64 |
| reportCount | Number of reports associated with the project. | int64 |
| hasSatelliteImage | Indicates whether a satellite image is available. | bool |

## Column Classification

### Categorical Columns
- description
- category
- componentCategories
- status
- location
- contractor
- infraYear
- programName
- sourceOfFunds
- livestreamUrl
- livestreamVideoId
- livestreamDetectedAt

### Numerical Columns
- budget
- amountPaid
- progress
- latitude
- longitude
- reportCount

### Boolean Columns
- isLive
- hasSatelliteImage

### Date Columns
- startDate
- completionDate